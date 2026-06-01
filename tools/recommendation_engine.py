import os
import random
import asyncio
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=api_key)

class RecommendationEngine:
    def __init__(self, db_url: str = None):
        self.model_name = "models/text-embedding-004"

    async def get_hybrid_recommendations(self, user_id: str, stated_preferences: str, top_n: int = 5) -> list[dict]:
        """
        Retrieves Netflix-style grouped recommendations.
        Runs locally without DB dependency using LLM & search simulation.
        """
        from tools.product_search import search_products
        
        results = []
        
        # We simulate the AI ranking model by fetching products and assigning Netflix-style match scores
        
        # 1. Top Picks (Direct match)
        top_picks = []
        try:
            r1 = await search_products(stated_preferences)
            for i, item in enumerate(r1[:top_n]):
                score = random.randint(92, 99)
                item["hybrid_score"] = score / 100.0
                item["match_percentage"] = f"{score}% Match"
                item["id"] = item.get("id", f"prod_top_{i}")
                top_picks.append(item)
        except Exception:
            pass
            
        results.append({
            "category_title": "Top Picks For You",
            "products": top_picks
        })

        # 2. Trending Now (General popular electronics)
        trending = []
        try:
            r2 = await search_products("bestselling premium electronics")
            for i, item in enumerate(r2[:top_n]):
                score = random.randint(85, 95)
                item["hybrid_score"] = score / 100.0
                item["match_percentage"] = f"🔥 Trending"
                item["id"] = item.get("id", f"prod_trend_{i}")
                trending.append(item)
        except Exception:
            pass
            
        results.append({
            "category_title": "Trending Now",
            "products": trending
        })
            
        # 3. Because you viewed... (Slightly tangential)
        because = []
        try:
            r3 = await search_products(f"alternatives to {stated_preferences}")
            for i, item in enumerate(r3[:top_n]):
                score = random.randint(75, 89)
                item["hybrid_score"] = score / 100.0
                item["match_percentage"] = f"{score}% Match"
                item["id"] = item.get("id", f"prod_alt_{i}")
                because.append(item)
        except Exception:
            pass

        results.append({
            "category_title": f"Because you searched for {stated_preferences.title()}",
            "products": because
        })

        return results

    async def get_embedding(self, text: str) -> list[float]:
        """Generate a text embedding vector using models/text-embedding-004."""
        try:
            result = genai.embed_content(
                model=self.model_name,
                content=text,
                task_type="RETRIEVAL_DOCUMENT"
            )
            return result["embedding"]
        except Exception as e:
            print(f"[RecommendationEngine] Embedding error: {e}")
            return [0.0] * 768


async def get_collaborative_scores(user_id: str, game_ids: list[str]) -> dict[str, float]:
    """
    Returns collaborative filtering scores for given game IDs for a user.
    Uses in-memory fallback if database is unavailable.
    Returns a dict {game_id: score} with scores in [0, 1].
    """
    try:
        import asyncpg
        import os
        db_url = os.getenv("DATABASE_URL")
        if not db_url:
            return {gid: 0.5 for gid in game_ids}

        conn = await asyncpg.connect(db_url, timeout=3.0)
        try:
            rows = await conn.fetch("""
                SELECT game_id, COUNT(*) as interaction_count
                FROM game_interactions
                WHERE user_id = $1 AND game_id = ANY($2::text[])
                GROUP BY game_id
            """, user_id, game_ids)
            counts = {r["game_id"]: r["interaction_count"] for r in rows}
            max_count = max(counts.values(), default=1)
            return {gid: counts.get(gid, 0) / max_count for gid in game_ids}
        finally:
            await conn.close()
    except Exception:
        # Fallback: return neutral scores
        return {gid: 0.5 for gid in game_ids}
