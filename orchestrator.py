import json
from agents.intake_agent import process_user_intent
from agents.discovery_agent import discover_products
from agents.comparison_agent import compare_products
from agents.purchase_agent import find_best_purchase_option
from agents.gaming_agent import GamingAgent
from tools.semantic_cache import SemanticCache
from tools.db_helper import save_product_to_db, record_interaction
from tools.lightgbm_ranker import LightGBMRanker

class AgentOrchestrator:
    def __init__(self, user_id: str = "anonymous_user"):
        self.user_id = user_id
        self.conversation_history = []
        self.current_products = []
        self.current_intent = {}
        self.locked_product = None      # For iterative swap
        self.gaming_agent = GamingAgent(user_id=user_id)
        
        self.cache = SemanticCache()
        self.ranker = LightGBMRanker()
        self.shown_products = set()
        self.swapped_products = set()

    def _looks_like_game_query(self, user_message: str) -> bool:
        """Detect video-game software queries before the generic product pipeline."""
        msg = user_message.lower()
        game_terms = [
            "ps5 games", "ps4 games", "xbox games", "steam games", "pc games", "rpg games",
            "action games", "sports games", "horror games", "switch games", "nintendo games",
            "ps5 game", "ps4 game", "xbox game", "steam game", "pc game", "rpg game",
            "action game", "sports game", "horror game", "switch game", "nintendo game"
        ]
        return any(term in msg for term in game_terms)

    async def handle_message(self, user_message: str) -> dict:
        """
        Main entry point. Routes message through appropriate agents.
        Includes Semantic Caching, DB logging, and LightGBM Re-scoring.
        """
        if self._looks_like_game_query(user_message):
            self.current_intent = {"product_category": "video_games"}
            res = await self.gaming_agent.handle_message(user_message)
            if isinstance(res, dict) and "products" in res:
                self.current_products = res["products"]
            return res

        # Step 0: Check Semantic Cache — only for ready/comparison queries, not clarification
        # We resolve the cache AFTER the intent is parsed to avoid returning stale clarifications
        cached_response = None
        try:
            cached_response = await self.cache.get_cached_response(user_message)
        except Exception as e:
            print(f"[Orchestrator] Cache lookup warning: {e}")

        # Step 1: Intake Agent understands intent
        intent = await process_user_intent(user_message, self.conversation_history)

        if intent.get("product_category") == "video_games":
            self.current_intent = intent
            res = await self.gaming_agent.handle_message(user_message)
            if isinstance(res, dict) and "products" in res:
                self.current_products = res["products"]
            return res

        self.conversation_history.append({
            "role": "user",
            "content": user_message
        })
        self.conversation_history.append({
            "role": "model",
            "content": intent.get("voice_response", "")
        })

        # Still needs clarification — return immediately without caching
        if intent["status"] == "need_clarification":
            return {
                "stage": "clarification",
                "voice_response": intent["voice_response"],
                "clarification_question": intent["clarification_question"],
                "options": intent.get("options") or get_options_for_category(intent.get("product_category"))
            }

        # Ready to search — check cache now
        if cached_response and isinstance(cached_response, dict) and cached_response.get("stage") == "comparison":
            await record_interaction(self.user_id, "cache_hit", "click")
            return cached_response

        # Ready to search
        self.current_intent = intent
        # Build a richer search query using the resolved category + use_case
        base_query = intent["search_query"] or ""
        category_prefix = intent.get("product_category", "").replace("_", " ")
        use_case_hint = intent.get("use_case", "") or ""
        if category_prefix and category_prefix.lower() not in base_query.lower():
            base_query = f"{use_case_hint} {category_prefix} {base_query}".strip()

        discovery = await discover_products(
            search_query=base_query,
            use_case=intent.get("use_case"),
            budget_inr=intent.get("budget_inr")
        )

        if not discovery.get("products") or len(discovery["products"]) < 2:
            return {
                "stage": "error",
                "voice_response": "I couldn't find matching products. Try rephrasing.",
            }

        products = discovery["products"]

        # Ensure products are unique by ID to prevent identical product comparison
        unique_products = []
        seen_ids = set()
        for p in products:
            if p.get("id") and p["id"] not in seen_ids:
                unique_products.append(p)
                seen_ids.add(p["id"])
        products = unique_products

        if len(products) < 2:
            return {
                "stage": "error",
                "voice_response": "I couldn't find enough matching products to compare. Try rephrasing.",
            }

        # Step 2: Save discovered products to database asynchronously & run ABSA
        for p in products:
            p["category"] = intent.get("product_category", "general")
            try:
                await save_product_to_db(p)
                # Record initial click interaction
                await record_interaction(self.user_id, p["id"], "click")
            except Exception as e:
                print(f"[Orchestrator] Error saving product to DB: {e}")

        # Step 3: Re-score/Re-rank products using LightGBM Ranker
        try:
            products = await self.ranker.re_rank_products(
                user_id=self.user_id,
                products=products,
                category=intent.get("product_category", "general"),
                budget=float(intent.get("budget_inr") or 0.0),
                use_case=intent.get("use_case", "general")
            )
        except Exception as e:
            print(f"[Orchestrator] LightGBM ranking warning: {e}")

        # Re-verify uniqueness after ranking
        unique_products = []
        seen_ids = set()
        for p in products:
            if p.get("id") and p["id"] not in seen_ids:
                unique_products.append(p)
                seen_ids.add(p["id"])
        products = unique_products

        self.current_products = products
        
        # Track that the top 2 products are shown in the session
        self.shown_products.add(products[0]["id"])
        self.shown_products.add(products[1]["id"])

        # Step 4: Comparison Agent (compare top 2 products after ranking)
        comparison = await compare_products(
            product_1=products[0],
            product_2=products[1],
            use_case=intent.get("use_case", "general")
        )

        response_payload = {
            "stage": "comparison",
            "voice_response": discovery["voice_summary"],
            "products": products[:2],
            "comparison": comparison,
        }

        # Cache the final response
        try:
            await self.cache.save_to_cache(user_message, response_payload)
        except Exception as e:
            print(f"[Orchestrator] Cache save warning: {e}")

        return response_payload

    async def swap_product(self, keep_product_id: str) -> dict:
        """
        User wants to compare a different product vs the one they kept.
        Locks the kept product, fetches a new alternative.
        """
        if self.current_intent.get("product_category") == "video_games":
            res = await self.gaming_agent.swap_game(keep_product_id)
            if isinstance(res, dict) and "products" in res:
                self.current_products = res["products"]
            return res

        kept = next((p for p in self.current_products if p["id"] == keep_product_id), None)
        if not kept:
            # Fallback if current_products wasn't set somehow
            res = await self.gaming_agent.swap_game(keep_product_id)
            if isinstance(res, dict) and "products" in res:
                self.current_products = res["products"]
            return res

        self.locked_product = kept
        
        # Record swap interaction
        await record_interaction(self.user_id, keep_product_id, "swap")
        self.swapped_products.add(keep_product_id)

        # Search for a fresh alternative (different brand)
        intent = self.current_intent
        new_query = f"{intent.get('use_case','')} {intent.get('product_category','')} not {kept['brand']}"

        discovery = await discover_products(
            search_query=new_query,
            use_case=intent.get("use_case"),
            budget_inr=intent.get("budget_inr"),
            avoid_brand=kept["brand"]
        )

        # Never return a product already shown or swapped during the session
        new_products = [
            p for p in discovery.get("products", []) 
            if p["id"] not in self.shown_products and p["id"] not in self.swapped_products and p["id"] != keep_product_id
        ]
        
        # Fall back to any non-duplicate if pool is exhausted
        if not new_products:
            new_products = [
                p for p in discovery.get("products", [])
                if p["id"] != keep_product_id
            ]

        if not new_products:
            return {"stage": "error", "voice_response": "No alternative found."}

        # Re-rank new products
        try:
            new_products = await self.ranker.re_rank_products(
                user_id=self.user_id,
                products=new_products,
                category=intent.get("product_category", "general"),
                budget=float(intent.get("budget_inr") or 0.0),
                use_case=intent.get("use_case", "general")
            )
        except Exception as e:
            print(f"[Orchestrator] LightGBM ranking swap warning: {e}")

        challenger = new_products[0]
        challenger["category"] = intent.get("product_category", "general")
        
        # Save challenger product
        try:
            await save_product_to_db(challenger)
            await record_interaction(self.user_id, challenger["id"], "click")
        except Exception as e:
            print(f"[Orchestrator] Error saving challenger to DB: {e}")

        self.current_products = [kept, challenger]
        self.shown_products.add(challenger["id"])

        comparison = await compare_products(
            product_1=kept,
            product_2=challenger,
            use_case=intent.get("use_case", "general")
        )

        return {
            "stage": "comparison",
            "voice_response": f"Here's {challenger['name']} compared to your locked pick.",
            "products": [kept, challenger],
            "comparison": comparison,
            "locked_product_id": kept["id"]
        }

    async def get_purchase_options(self, product_id: str) -> dict:
        """
        User clicked 'Buy Now'. Find cheapest store.
        """
        if self.current_intent.get("product_category") == "video_games":
            return await self.gaming_agent.get_purchase_options(product_id)

        product = next((p for p in self.current_products if p["id"] == product_id), None)
        if not product:
            return await self.gaming_agent.get_purchase_options(product_id)

        # Record buy interaction
        await record_interaction(self.user_id, product_id, "buy")

        purchase_data = await find_best_purchase_option(product["name"], product.get("price_numeric"))

        return {
            "stage": "purchase",
            "voice_response": purchase_data["voice_summary"],
            "product": product,
            "purchase_data": purchase_data
        }


def get_options_for_category(category: str) -> list:
    options_map = {
        "gaming_laptop": ["Under 90000 AAA gaming", "Under 70000 esports", "Premium RTX gaming"],
        "smart_tv": ["55 inch OLED", "55 inch QLED", "43 inch budget 4K"],
        "headphones": ["Noise cancellation", "Gaming", "Studio sound", "Travel"],
        "earbuds": ["Calls", "ANC", "Workout", "Gaming"],
        "video_games": ["PS5 RPG", "Xbox action", "Steam strategy", "Mobile multiplayer"],
        "smartphones": ["Camera", "Battery", "Gaming", "General"],
    }
    return options_map.get(category, [])
