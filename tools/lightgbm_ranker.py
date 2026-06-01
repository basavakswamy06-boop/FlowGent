import os
import json
try:
    import lightgbm as lgb
except ImportError:
    lgb = None
import numpy as np
try:
    import asyncpg
except ImportError:
    asyncpg = None
from dotenv import load_dotenv

load_dotenv()

MODEL_PATH = "tools/lightgbm_ranker.txt"

class LightGBMRanker:
    def __init__(self, db_url: str = None):
        self.db_url = db_url or os.getenv("DATABASE_URL")
        self.model = None
        self.load_model()

    def load_model(self):
        if os.path.exists(MODEL_PATH):
            try:
                self.model = lgb.Booster(model_file=MODEL_PATH)
                print("[LightGBMRanker] Loaded pre-trained model successfully.")
            except Exception as e:
                print(f"[LightGBMRanker] Error loading model: {e}")

    async def get_user_brand_familiarity(self, conn, user_id: str) -> dict:
        """Fetch how often a user has interacted with/bought different brands to calculate familiarity."""
        rows = await conn.fetch("""
            SELECT p.brand, COUNT(*) as count
            FROM interactions i
            JOIN products p ON i.product_id = p.id
            WHERE i.user_id = $1
            GROUP BY p.brand
        """, user_id)
        
        familiarity = {}
        if not rows:
            return familiarity
        max_count = max(r["count"] for r in rows) or 1
        return {r["brand"]: float(r["count"]) / max_count for r in rows}

    def compute_features(self, product: dict, budget: float, brand_familiarity: dict, use_case: str) -> list[float]:
        """
        Compute features for a product to rank it.
        Features list:
        0: price_delta_ratio (price / budget, closer to 1 is better)
        1: rating (out of 5.0)
        2: reviews_log (log1p of review count)
        3: brand_familiarity (0.0 to 1.0 based on past user picks)
        4: use_case_match (1.0 if product category/specs align with stated use case, else 0.0)
        """
        price = float(product.get("price_numeric") or product.get("price") or 0.0)
        
        # 1. Price delta ratio
        price_delta_ratio = price / budget if budget > 0 else 1.0

        # 2. Rating
        rating = float(product.get("rating") or 0.0)

        # 3. Reviews log
        reviews = float(product.get("reviews") or 0.0)
        reviews_log = float(np.log1p(reviews))

        # 4. Brand familiarity
        brand = product.get("brand", "")
        familiarity = brand_familiarity.get(brand, 0.0)

        # 5. Use case match
        use_case_match = 0.0
        desc = (product.get("name", "") + " " + str(product.get("specs", ""))).lower()
        if use_case == "gaming" and any(x in desc for x in ["rtx", "gpu", "gaming", "dedicated"]):
            use_case_match = 1.0
        elif use_case == "creator" and any(x in desc for x in ["oled", "display", "creator", "ips", "color"]):
            use_case_match = 1.0
        elif use_case == "office" and any(x in desc for x in ["thin", "light", "battery", "ryzen 5", "core i5"]):
            use_case_match = 1.0
        
        return [price_delta_ratio, rating, reviews_log, familiarity, use_case_match]

    async def re_rank_products(self, user_id: str, products: list[dict], category: str, budget: float = None, use_case: str = None) -> list[dict]:
        """
        Re-ranks a list of products using the LightGBM LambdaMART ranker.
        Falls back to sorting by simple rating/reviews if no model is loaded.
        """
        if not products:
            return []

        # If budget is not specified, default to average price of products in list
        if not budget:
            prices = [float(p.get("price_numeric") or 0.0) for p in products if p.get("price_numeric")]
            budget = np.mean(prices) if prices else 1.0

        if os.getenv("ENABLE_DB_RANKING", "false").lower() != "true":
            brand_familiarity = {}
        elif not asyncpg:
            print("[LightGBMRanker] asyncpg not installed, bypassing database brand familiarity check.")
            brand_familiarity = {}
        else:
            if not self.db_url:
                brand_familiarity = {}
            else:
                conn = await asyncpg.connect(self.db_url, timeout=2.0)
                try:
                    brand_familiarity = await self.get_brand_familiarity_safe(conn, user_id)
                except Exception as e:
                    print(f"[LightGBMRanker] Error fetching familiarity: {e}")
                    brand_familiarity = {}
                finally:
                    await conn.close()

        # Compute features for all products
        feature_matrix = []
        for p in products:
            feats = self.compute_features(p, budget, brand_familiarity, use_case or "")
            feature_matrix.append(feats)

        # Predict scores
        if self.model:
            try:
                scores = self.model.predict(np.array(feature_matrix))
                for i, p in enumerate(products):
                    p["ranking_score"] = float(scores[i])
                products.sort(key=lambda x: x["ranking_score"], reverse=True)
                return products
            except Exception as e:
                print(f"[LightGBMRanker] Prediction error: {e}. Falling back to heuristic sorting.")

        # Heuristic fallback (sorting by rating * log(reviews))
        for p in products:
            rating = float(p.get("rating") or 0.0)
            reviews = float(p.get("reviews") or 0.0)
            p["ranking_score"] = rating * np.log1p(reviews)
        products.sort(key=lambda x: x["ranking_score"], reverse=True)
        return products

    async def get_brand_familiarity_safe(self, conn, user_id: str) -> dict:
        try:
            # Check if interactions table exists
            table_check = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'interactions'
                );
            """)
            if not table_check:
                return {}
            return await self.get_user_brand_familiarity(conn, user_id)
        except Exception:
            return {}

    async def train_model(self):
        """
        Loads user interaction logs, builds a pairwise training dataset grouped by session,
        trains the LightGBM LambdaMART ranker, and logs metrics with MLflow tracking.
        """
        if not asyncpg:
            print("[LightGBMRanker] asyncpg not installed. Skipping model training.")
            return
        conn = await asyncpg.connect(self.db_url)
        try:
            # Check for enough interactions
            count = await conn.fetchval("SELECT COUNT(*) FROM interactions")
            if count < 50:
                print(f"[LightGBMRanker] Insufficient data to train ranker ({count} < 50 interactions). skipping.")
                return

            print(f"[LightGBMRanker] Training ranker with {count} interactions...")
            
            # Fetch user interactions joined with products to construct features
            rows = await conn.fetch("""
                SELECT i.user_id, i.product_id, i.interaction_type, i.dwell_time,
                       p.price as price_numeric, p.rating, p.reviews, p.brand, p.category, p.specs
                FROM interactions i
                JOIN products p ON i.product_id = p.id
            """)

            # Construct queries/sessions. We will treat each user_id + category combo as a query/group.
            # To simplify, let's group by user_id and category
            groups = {}
            for r in rows:
                group_key = f"{r['user_id']}_{r['category']}"
                if group_key not in groups:
                    groups[group_key] = []
                groups[group_key].append(r)

            X = []
            y = []
            group_sizes = []

            # Define relevance targets
            relevance = {
                "buy": 5.0,
                "swap": -1.0,  # swapped products are negative signals
                "click": 1.0,
                "hover": 0.5
            }

            for group_key, items in groups.items():
                if len(items) < 2:
                    continue  # LambdaMART needs comparisons (size >= 2)
                
                # Retrieve average price in this group as a budget proxy
                group_prices = [float(item["price_numeric"] or 0) for item in items if item["price_numeric"]]
                avg_price = np.mean(group_prices) if group_prices else 1.0

                # Compute brand familiarity for the user inside this group
                user_id = group_key.split("_")[0]
                user_familiarity = await self.get_user_brand_familiarity(conn, user_id)

                for item in items:
                    feats = self.compute_features(
                        product=dict(item),
                        budget=avg_price,
                        brand_familiarity=user_familiarity,
                        use_case=""
                    )
                    X.append(feats)
                    
                    # Calculate label (relevance)
                    base_rel = relevance.get(item["interaction_type"], 0.1)
                    # Boost with dwell time if hover or click
                    if item["interaction_type"] in ("click", "hover"):
                        base_rel += min(item["dwell_time"] / 60.0, 1.0)
                    y.append(base_rel)

                group_sizes.append(len(items))

            if not X:
                print("[LightGBMRanker] No valid training sessions constructed.")
                return

            X = np.array(X)
            y = np.array(y)

            # MLflow tracking
            try:
                import mlflow
                mlflow.set_experiment("FlowGent_LGBM_Ranker")
                mlflow.start_run()
                mlflow.log_param("num_features", X.shape[1])
                mlflow.log_param("num_groups", len(group_sizes))
            except ImportError:
                mlflow = None
                print("[LightGBMRanker] MLflow not installed. Training without tracking.")

            # Create LightGBM Dataset for ranking
            train_data = lgb.Dataset(X, label=y, group=group_sizes)
            params = {
                "objective": "lambdarank",
                "metric": "ndcg",
                "ndcg_eval_at": [1, 3],
                "learning_rate": 0.05,
                "num_leaves": 15,
                "min_data_in_leaf": 2,
                "verbosity": -1
            }

            # Train Booster
            booster = lgb.train(
                params,
                train_data,
                num_boost_round=100
            )

            # Save Booster
            booster.save_model(MODEL_PATH)
            self.model = booster
            print(f"[LightGBMRanker] Successfully trained and saved LightGBM LambdaMART ranker to {MODEL_PATH}")

            if mlflow:
                mlflow.log_metric("ndcg_at_1", float(booster.eval(train_data)[0][2])) # Eval string parsing helper
                mlflow.end_run()

        except Exception as e:
            print(f"[LightGBMRanker] Error training ranker: {e}")
        finally:
            await conn.close()


# ── Gaming-specific re-ranker (Agent 6) ──────────────────────────────────────

async def rerank_games(games: list[dict], user_profile: dict, user_id: str) -> list[dict]:
    """
    LightGBM-style re-scoring for games.
    Features: metacritic, genre affinity match, avg_playtime, multiplayer pref.
    Falls back to heuristic if model not loaded or too few interactions.
    """
    if not games:
        return games

    genre_affinity: dict = user_profile.get("genre_affinity", {})
    multiplayer_pref: float = float(user_profile.get("multiplayer_pref", 0.5))

    for game in games:
        metacritic = float(game.get("metacritic") or 70) / 100.0
        game_genres = game.get("genres", [])
        affinity_score = max(
            (genre_affinity.get(g, 0.3) for g in game_genres),
            default=0.3
        )
        playtime = float(game.get("avg_playtime_hrs") or 20) / 100.0
        is_free_bonus = 0.1 if game.get("is_free") else 0.0
        multi_score = multiplayer_pref if game.get("multiplayer") else (1.0 - multiplayer_pref) * 0.5
        similarity = float(game.get("similarity", 0.5))

        score = (
            metacritic      * 0.30 +
            affinity_score  * 0.35 +
            playtime        * 0.10 +
            similarity      * 0.15 +
            multi_score     * 0.05 +
            is_free_bonus   * 0.05
        )
        game["_score"] = round(score, 4)
        game["_base_score"] = game["_score"]

    games.sort(key=lambda x: -x.get("_score", 0))
    return games
