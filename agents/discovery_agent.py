import asyncio
import os
import json
import google.generativeai as genai

from engines.category_classifier import classify_category
from engines.taste_engine import get_profile
from tools.curated_catalog import get_catalog

DISCOVERY_SYSTEM_PROMPT = """
You are a spec-writer assistant. You will receive a list of real consumer electronics products with their correct names, brands, prices, and images already filled in.

YOUR ONLY JOB: Add accurate technical specifications for each product in the specs object.

CRITICAL RULES:
1. DO NOT change the id, name, brand, price, price_numeric, image, rating, reviews fields — copy them EXACTLY as provided.
2. ONLY fill in the "specs" object using the category-specific schema below.
3. DO NOT hallucinate product names. Use exactly what is given.
4. Return ONLY valid JSON, no markdown, no explanation.

SPEC SCHEMAS (use only the fields for the given category):

SMARTPHONES:
  chipset, ram, storage, display, rear_camera, battery, charging

HEADPHONES:
  driver, anc, battery_life, connectivity, weight

EARBUDS:
  driver, anc, battery_buds, battery_case, connectivity, codecs

SMART TV:
  screen_size, panel_type, resolution, refresh_rate, hdr_support, smart_os

VIDEO GAMES:
  platform, genre, developer, release_year, online_multiplayer

OUTPUT FORMAT (return this exact structure):
{
  "products": [
    {
      "id": "<copy from input>",
      "name": "<copy from input>",
      "brand": "<copy from input>",
      "image": "<copy from input>",
      "price": "<copy from input>",
      "price_numeric": <copy from input>,
      "rating": <copy from input>,
      "reviews": <copy from input>,
      "specs": { <fill in from schema above> },
      "pros": ["strength 1", "strength 2"],
      "cons": ["limitation 1", "limitation 2"]
    }
  ],
  "voice_summary": "One sentence comparing the two products."
}
"""


def get_discovery_model():
    if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
        raise ValueError("LLM agents disabled")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=DISCOVERY_SYSTEM_PROMPT
    )


def _get_curated_top2(category: str, use_case: str = None, budget_inr: int = None, avoid_brand: str = None) -> list:
    """Get 10-20 product candidates from the main database/catalog for ranking."""
    from engines.discovery_engine import discover_products as db_discover_products
    
    # Fetch a large pool of candidate products (up to 20)
    raw_products = db_discover_products(
        category=category,
        budget_max=budget_inr,
        limit=20
    )
    
    # If category is not in db catalog (e.g. video_games), fall back to curated catalog
    if not raw_products:
        products = get_catalog(category)
    else:
        # Map DB catalog structure to frontend compatible product structure
        products = []
        unsplash_images = {
            "smartphones": [
                "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1598327105666-5b89351aff97?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1580910051074-3eb694886505?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1510557880182-3d4d3cba35a5?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1610945265064-0e34e5519bbf?w=900&auto=format&fit=crop&q=85",
            ],
            "gaming_laptop": [
                "https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=900&auto=format&fit=crop&q=85",
            ],
            "smart_tv": [
                "https://images.unsplash.com/photo-1593305841991-05c297ba4575?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1593784991095-a205069470b6?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1461151304267-38535e780c79?w=900&auto=format&fit=crop&q=85",
            ],
            "headphones": [
                "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1484704849700-f032a568e944?w=900&auto=format&fit=crop&q=85",
            ],
            "earbuds": [
                "https://images.unsplash.com/photo-1606220945770-b5b6c2c55bf1?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1590658268037-6bf12165a8df?w=900&auto=format&fit=crop&q=85",
                "https://images.unsplash.com/photo-1608156639585-b3a032ef9689?w=900&auto=format&fit=crop&q=85",
            ]
        }
        
        for p in raw_products:
            price_numeric = float(p.get("price") or 0.0)
            specs = p.get("features") or p.get("specs") or {}
            
            img_list = unsplash_images.get(category) or unsplash_images["smartphones"]
            img_idx = hash(p.get("name", "")) % len(img_list)
            image_url = img_list[img_idx]
            
            products.append({
                "id": p.get("id"),
                "name": p.get("name"),
                "brand": p.get("brand"),
                "image": p.get("image") or image_url,
                "price": f"₹{price_numeric:,.0f}",
                "price_numeric": price_numeric,
                "rating": p.get("rating", 4.5),
                "reviews": int((price_numeric % 900) + 120),
                "specs": specs,
                "pros": p.get("pros") or ["Excellent design", "Premium performance"],
                "cons": p.get("cons") or ["Premium cost"]
            })

    # Exclude avoided brand if swapping
    if avoid_brand:
        products = [p for p in products if p.get("brand", "").lower() != avoid_brand.lower()]

    # Budget filter (if fallback is used)
    if budget_inr:
        affordable = [p for p in products if p.get("price_numeric", 0) <= budget_inr]
        if len(affordable) >= 2:
            products = affordable

    # Use-case tag boost: sort so matching tags come first
    if use_case:
        uc = use_case.lower()
        def score(p):
            tags = [t.lower() for t in p.get("tags", [])]
            return 1 if uc in tags else 0
        products = sorted(products, key=score, reverse=True)

    # Ensure different brands in candidates pool if possible, but keep 10-20 list size
    # So we don't truncate the list unnecessarily
    return products[:20]


async def discover_products(search_query: str, use_case: str = None, budget_inr: int = None, user_id: str = "anonymous", avoid_brand: str = None) -> dict:
    """
    Product Discovery using the curated catalog as the authoritative source.
    Gemini is only used to add technical specs — never to change product identity.
    """
    # 1. Classify category
    category = classify_category(search_query)
    if category == "unknown":
        # Try to infer from query keywords
        q = search_query.lower()
        if any(w in q for w in ["phone", "mobile", "smartphone", "iphone", "galaxy", "pixel", "oneplus",
                                  "redmi", "realme", "poco", "vivo", "oppo"]):
            category = "smartphones"
        elif any(w in q for w in ["headphone", "headset", "over-ear", "over ear"]):
            category = "headphones"
        elif any(w in q for w in ["earbud", "airpod", "buds", "tws", "in-ear", "truly wireless"]):
            category = "earbuds"
        elif any(w in q for w in ["tv", "television", "oled", "qled"]):
            category = "smart_tv"
        elif any(w in q for w in ["game", "ps5", "xbox", "steam", "playstation", "nintendo"]):
            category = "video_games"
        elif any(w in q for w in ["laptop", "notebook", "rtx", "gtx", "gaming laptop"]):
            category = "gaming_laptop"
        else:
            category = "smartphones"  # safe default

    # 2. Get top candidates from main database/catalog
    top_2 = _get_curated_top2(category, use_case, budget_inr, avoid_brand)

    if not top_2:
        return {
            "products": [],
            "voice_summary": "Sorry, I couldn't find any matching products."
        }

    # 3. Build fallback response using curated data directly (no LLM needed)
    fallback_response = {
        "products": top_2,
        "voice_summary": f"Here are the top {category.replace('_', ' ')} options I found for you."
    }

    # 4. Try to enrich with specs via Gemini (optional enhancement)
    try:
        model = get_discovery_model()

        # Strip internal fields before sending to LLM
        clean_input = []
        for p in top_2:
            clean_input.append({
                "id": p["id"],
                "name": p["name"],
                "brand": p["brand"],
                "image": p.get("image", ""),
                "price": p.get("price", ""),
                "price_numeric": p.get("price_numeric", 0),
                "rating": p.get("rating", 0),
                "reviews": p.get("reviews", 0),
            })

        prompt = f"""Category: {category}
Use Case: {use_case or "general"}

Products to enrich with specs (DO NOT change any field below, only add specs):
{json.dumps(clean_input, indent=2)}

Add accurate specs for these exact products and return the complete JSON."""

        response = await asyncio.wait_for(
            model.generate_content_async(prompt, request_options={"timeout": 15.0}),
            timeout=20.0,
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        parsed = json.loads(raw.strip())
        enriched_products = parsed.get("products", [])

        # CRITICAL: Always force-inject authoritative data from curated catalog
        # The LLM must never change name, brand, price, image
        for i, p in enumerate(enriched_products):
            if i < len(top_2):
                src = top_2[i]
                p["id"] = src["id"]
                p["name"] = src["name"]
                p["brand"] = src["brand"]
                p["image"] = src.get("image", "")
                p["price"] = src.get("price", "")
                p["price_numeric"] = src.get("price_numeric", 0)
                p["rating"] = src.get("rating", p.get("rating", 0))
                p["reviews"] = src.get("reviews", p.get("reviews", 0))

        return {
            "products": enriched_products,
            "voice_summary": parsed.get("voice_summary", fallback_response["voice_summary"])
        }

    except Exception as e:
        print(f"[DiscoveryAgent] LLM enrichment failed, using curated data directly: {e}")
        return fallback_response
