import os
import json
import google.generativeai as genai

VALID_CATEGORIES = ["smartphones", "smart_tv", "gaming_laptop", "headphones", "earbuds", "video_games"]

SYSTEM_PROMPT = """
You are a precise Category Classifier for a product recommendation platform.
You must map the user's query to exactly one of the supported categories.
Supported categories: smartphones, smart_tv, gaming_laptop, headphones, earbuds, video_games.

Strict Rules:
- "oled display phone" -> smartphones
- "phone with 4k recording" -> smartphones
- "55 inch 4k television" -> smart_tv
- "oled tv" -> smart_tv
- "gaming laptop" -> gaming_laptop
- "video games" -> video_games
Never misclassify a smartphone as a TV just because it mentions "oled", "hdr", "amoled", "qled", or "4k". If it mentions phone, mobile, smartphone, it is ALWAYS a smartphone.

Return JSON EXACTLY matching this schema:
{
  "category": "smartphones" | "smart_tv" | "gaming_laptop" | "headphones" | "earbuds" | "video_games" | "unknown",
  "confidence": float
}
"""

def get_model():
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=SYSTEM_PROMPT,
        generation_config={"response_mime_type": "application/json"}
    )

def classify_category(query: str) -> str:
    if not query or not isinstance(query, str):
        return "unknown"
        
    # 1. Rule Engine First
    category = _rule_based_classification(query)
    if category != "unknown":
        return category
        
    # 2. Gemini Fallback for ambiguous queries
    try:
        model = get_model()
        response = model.generate_content(query)
        result = json.loads(response.text)
        
        category = result.get("category", "unknown")
        confidence = float(result.get("confidence", 0.0))
        
        if category in VALID_CATEGORIES and confidence >= 0.7:
            return category
    except Exception as e:
        print(f"[CategoryClassifier] Error: {e}")
        
    return "unknown"

def _rule_based_classification(query: str) -> str:
    q = query.lower()

    # ── 0. Headphones & Earbuds FIRST (before smartphones, because "headphone" contains "phone") ──
    if any(w in q for w in ["headphone", "headphones", "over ear", "over-ear", "on-ear",
                              "noise cancelling headphone", "noise canceling headphone",
                              "wh-1000", "quietcomfort", "momentum 4", "bose qc",
                              "gaming headset", "gaming headphone"]):
        return "headphones"

    if any(w in q for w in ["earbud", "earbuds", "airpods", "tws", "in-ear", "truly wireless",
                              "wf-1000", "galaxy buds", "galaxy bud", "gaming earbud"]):
        return "earbuds"
    # "buds" alone can match "earbuds" but also "headphone buds" — only match if NOT headphone context
    if "buds" in q and "headphone" not in q:
        return "earbuds"

    # ── 1. TV (check early before "gaming" triggers laptop) ──────────────────
    if "tv" in q or "television" in q or "qled" in q or ("oled" in q and "phone" not in q and "mobile" not in q):
        if any(w in q for w in ["phone", "mobile", "smartphone"]):
            return "smartphones"
        return "smart_tv"

    # ── 2. Smartphones ────────────────────────────────────────────────────────
    if any(w in q for w in [
        "smartphone", "mobile phone", "iphone", "android phone", "pixel phone", "galaxy s",
        "oneplus", "redmi", "realme", "poco", "vivo", "oppo", "motorola", "nokia phone",
        "nothing phone", "samsung galaxy", "mi phone", "gaming phone", "phone for gaming",
    ]):
        return "smartphones"
    # "phone" alone (not part of "headphone") — check it's actually a phone context
    if " phone" in q or q.startswith("phone") or "mobile" in q:
        return "smartphones"

    # ── 3. Video games (must be BEFORE laptop so "pc game" / "ps5 game" → video_games) ──
    # ONLY explicit game searches: "PS5 games", "Xbox games", "RPG games" or specific platform games
    game_terms = [
        "ps5 game", "ps4 game", "xbox game", "steam game", "pc game", "rpg game",
        "action game", "sports game", "horror game", "switch game", "nintendo game",
        "ps5 games", "ps4 games", "xbox games", "steam games", "pc games", "rpg games",
        "action games", "sports games", "horror games", "switch games", "nintendo games"
    ]
    if any(term in q for term in game_terms):
        return "video_games"

    # ── 4. Gaming laptops ────────────────────────────────────────────────────
    if any(w in q for w in ["laptop", "notebook", "gaming laptop", "rtx", "gtx"]):
        return "gaming_laptop"

    return "unknown"

