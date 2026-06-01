import asyncio
import json
import os
import re

import google.generativeai as genai

from engines.category_classifier import classify_category


SUPPORTED_CATEGORIES = {"gaming_laptop", "smart_tv", "headphones", "earbuds", "video_games", "smartphones"}

# Category-specific clarification questions (asked when category is known but preferences unknown)
QUESTION_MAP = {
    "gaming_laptop": "What is your budget and gaming priority: casual esports, AAA gaming, or creator workstation?",
    "smart_tv": "What screen size and display type do you prefer — 43, 55, or 65 inch; OLED, QLED, or LED?",
    "headphones": "What do you want headphones for — noise cancellation, gaming, studio sound, or travel?",
    "earbuds": "Do you want earbuds mainly for calls, noise cancellation, workouts, or low-latency gaming?",
    "video_games": "Which platform and genre — PS5, Xbox, Steam, or PC; RPG, action, sports, or horror?",
    "smartphones": "What matters most — camera quality, battery life, gaming performance, or overall value? And your budget?",
    "other": "I can compare smartphones, gaming laptops, smart TVs, headphones, earbuds, or video games. Which one?",
}

OPTION_MAP = {
    "gaming_laptop": ["Under ₹90,000 AAA Gaming", "Under ₹70,000 Esports", "Premium RTX Creator"],
    "smart_tv": ["55 inch OLED", "55 inch QLED", "43 inch Budget 4K"],
    "headphones": ["Noise Cancellation", "Gaming", "Studio Sound", "Travel"],
    "earbuds": ["Calls", "ANC", "Workout", "Low-latency Gaming"],
    "video_games": ["PS5 RPG", "Xbox Action", "Steam Strategy", "Mobile Multiplayer"],
    "smartphones": ["Best Camera", "Best Battery", "Gaming", "Best Value"],
    "other": ["Smartphones", "Gaming Laptops", "Smart TVs", "Headphones", "Earbuds", "Video Games"],
}

# These are short single-word/phrase answers that can ONLY make sense as a response to a clarification question
CLARIFICATION_ANSWERS = {
    # smartphones
    "camera": ("smartphones", "camera"),
    "best camera": ("smartphones", "camera"),
    "battery": ("smartphones", "battery"),
    "best battery": ("smartphones", "battery"),
    "gaming": (None, "gaming"),   # ambiguous — gaming can be phones/laptops/TVs
    "general": ("smartphones", "general"),
    "value": ("smartphones", "value"),
    "best value": ("smartphones", "value"),
    # headphones-specific
    "noise cancellation": (None, "anc"),   # None = use prior history category
    "noise cancelling": (None, "anc"),
    "studio sound": ("headphones", "music"),
    "travel": (None, "travel"),             # can be headphones or earbuds
    "anc": (None, "anc"),                   # ANC applies to both headphones and earbuds
    # earbuds-specific
    "calls": ("earbuds", "calls"),
    "workout": ("earbuds", "workout"),
    "low-latency gaming": ("earbuds", "gaming"),
    "low latency gaming": ("earbuds", "gaming"),
    # smart tv
    "55 inch oled": ("smart_tv", "movies"),
    "55 inch qled": ("smart_tv", "gaming"),
    "43 inch budget 4k": ("smart_tv", "budget"),
    "oled": ("smart_tv", "movies"),
    "qled": ("smart_tv", None),
    # video games
    "ps5 rpg": ("video_games", "rpg"),
    "xbox action": ("video_games", "action"),
    "steam strategy": ("video_games", "strategy"),
    "mobile multiplayer": ("video_games", "multiplayer"),
    # generic
    "smartphones": ("smartphones", None),
    "headphones": ("headphones", None),
    "earbuds": ("earbuds", None),
    "smart tvs": ("smart_tv", None),
    "gaming laptops": ("gaming_laptop", "gaming"),
    "video games": ("video_games", None),
}

INTAKE_SYSTEM_PROMPT = """
You are the Intake Agent of a consumer electronics comparison assistant.

══════════════════════════════════════════════════════════
SUPPORTED CATEGORIES (exactly 6):
══════════════════════════════════════════════════════════
  smartphones   — phones, mobiles (Samsung, Apple, OnePlus, Pixel, Redmi, etc.)
  headphones    — over-ear, on-ear, noise-cancelling headphones
  earbuds       — true wireless earbuds, AirPods, in-ear wireless
  smart_tv      — televisions, OLED, QLED, LED TVs
  video_games   — game titles for PS5, Xbox, Steam, PC, mobile
  gaming_laptop — gaming notebooks with RTX / AMD GPUs

══════════════════════════════════════════════════════════
CATEGORY DETECTION RULES (strict, no exceptions):
══════════════════════════════════════════════════════════
- "gaming phone" / "best phone for gaming"  → smartphones
- "gaming earbuds" / "low latency earbuds"  → earbuds
- "gaming headset" / "gaming headphones"    → headphones
- "gaming TV" / "55 inch TV for gaming"     → smart_tv
- "PS5 games" / "RPG games" / "Xbox games"  → video_games
- "gaming laptop" / "RTX laptop"            → gaming_laptop

══════════════════════════════════════════════════════════
IMPORTANT — SHORT ANSWER DETECTION:
══════════════════════════════════════════════════════════
If the user sends a SHORT reply (1-3 words) like "Camera", "Battery", "Gaming",
"Noise Cancellation", "PS5 RPG", etc., look at the conversation history to
find which category was last asked about. Use that category, not "other".

══════════════════════════════════════════════════════════
CLARIFICATION QUESTIONS — ask EXACTLY these per category:
══════════════════════════════════════════════════════════
smartphones:    "What matters most — camera, battery life, gaming performance, or overall value? And what's your budget?"
headphones:     "Do you primarily want headphones for noise cancellation, music, gaming, or travel? Any budget in mind?"
earbuds:        "Do you want earbuds mainly for calls, ANC, workouts, or low-latency gaming? What's your budget?"
smart_tv:       "What screen size and panel do you prefer — 43, 55, or 65 inch; OLED, QLED, or LED? And your budget?"
video_games:    "Which platform and genre — PS5, Xbox, Steam, or PC; RPG, action, sports, or horror?"
gaming_laptop:  "What is your budget and gaming level — casual esports, AAA gaming, or creator workstation?"

══════════════════════════════════════════════════════════
OUTPUT FORMAT — respond in this exact JSON, nothing else:
══════════════════════════════════════════════════════════
{
  "status": "need_clarification" | "ready",
  "product_category": "smartphones" | "headphones" | "earbuds" | "smart_tv" | "video_games" | "gaming_laptop" | "other",
  "use_case": "camera" | "battery" | "gaming" | "music" | "anc" | "calls" | "workout" | "travel" | "movies" | "budget" | "value" | "rpg" | "action" | "strategy" | null,
  "budget_inr": 50000 | null,
  "clarification_question": "one specific question as listed above, or null if ready",
  "search_query": "best camera smartphone under 50000" | null,
  "voice_response": "friendly spoken response under 2 sentences"
}

DECISION RULES:
- If category is known but NO preferences given → need_clarification, ask the category question.
- If user gives ANY concrete preference (use_case OR budget) → status MUST BE "ready".
- Do NOT ask for more details if at least one preference is already provided.
- Short answer (1-3 words) matching a known use-case → "ready" with that use-case.
"""


def get_model():
    if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
        raise ValueError("LLM agents disabled")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=INTAKE_SYSTEM_PROMPT,
    )


def _extract_budget(message: str) -> int | None:
    budget_match = re.search(r"(\d[\d,]*)\s*(k|thousand|lakh|lac)?", message)
    if not budget_match:
        return None

    raw_num = int(budget_match.group(1).replace(",", ""))
    suffix = (budget_match.group(2) or "").lower()
    if suffix in ("k", "thousand"):
        raw_num *= 1000
    elif suffix in ("lakh", "lac"):
        raw_num *= 100000
    return raw_num if raw_num >= 1000 else None


def _detect_category(text: str) -> tuple[str, str | None]:
    category = classify_category(text)

    use_case = None
    t = text.lower()
    if category == "smartphones":
        if any(w in t for w in ["camera", "photo"]): use_case = "camera"
        elif "gaming" in t: use_case = "gaming"
        elif "battery" in t: use_case = "battery"
        elif "value" in t: use_case = "value"
    elif category == "smart_tv":
        if "gaming" in t: use_case = "gaming"
        elif any(w in t for w in ["movie", "cinema", "oled"]): use_case = "movies"
    elif category == "headphones":
        if any(w in t for w in ["anc", "noise cancel"]): use_case = "anc"
        elif "gaming" in t: use_case = "gaming"
        elif "music" in t: use_case = "music"
        elif "travel" in t: use_case = "travel"
    elif category == "earbuds":
        if "call" in t: use_case = "calls"
        elif "workout" in t: use_case = "workout"
        elif any(w in t for w in ["gaming", "low latency"]): use_case = "gaming"
        elif "anc" in t or "noise" in t: use_case = "anc"
    elif category == "gaming_laptop":
        use_case = "gaming"
    elif category == "video_games":
        if "rpg" in t: use_case = "rpg"
        elif "action" in t: use_case = "action"
        elif "sports" in t: use_case = "sports"
        elif "horror" in t: use_case = "horror"
        elif "strategy" in t: use_case = "strategy"

    return category, use_case


def _has_specific_detail(category: str, message: str, budget: int | None) -> bool:
    category_keywords = {
        "gaming_laptop": ["under", "budget", "cheap", "premium", "rtx", "aaa", "esports", "creator", "workstation"],
        "smart_tv": ["under", "budget", "43", "50", "55", "65", "oled", "qled", "led", "dolby", "gaming"],
        "headphones": ["under", "budget", "anc", "noise", "gaming", "studio", "music", "travel"],
        "earbuds": ["under", "budget", "anc", "noise", "calls", "call", "workout", "gaming", "low latency"],
        "video_games": ["ps5", "ps4", "xbox", "steam", "mobile", "rpg", "action", "sports", "horror", "strategy", "pc game"],
        "smartphones": ["under", "budget", "camera", "battery", "gaming", "screen", "amoled", "iphone", "android", "pixel", "value"],
    }
    detail_keywords = category_keywords.get(category, [])
    return bool(budget) or any(keyword in message.lower() for keyword in detail_keywords)


def _extract_prior_category_from_history(conversation_history: list) -> str | None:
    """
    Scan conversation history (newest first) for clarification questions
    to figure out which category was being discussed.
    """
    for item in reversed(conversation_history):
        content = item.get("content", "").lower()
        if "what matters most" in content or "camera" in content and "battery" in content:
            return "smartphones"
        if "noise cancellation" in content and "headphone" in content:
            return "headphones"
        if "calls" in content and "earbud" in content:
            return "earbuds"
        if "screen size" in content and "panel" in content:
            return "smart_tv"
        if "platform" in content and "genre" in content:
            return "video_games"
        if "gaming level" in content or "esports" in content or "creator workstation" in content:
            return "gaming_laptop"
    return None


def _local_intent_fallback(user_message: str, conversation_history: list) -> dict:
    """Keyword-based intent extraction with category-context awareness."""
    msg = user_message.lower().strip()
    history_text = " ".join(item.get("content", "") for item in conversation_history).lower()
    combined = f"{history_text} {msg}".strip()

    comparison_keywords = [" vs ", " versus ", " compare ", "difference between"]
    is_comparison = any(keyword in msg for keyword in comparison_keywords) or (
        msg.startswith("compare") and " and " in msg
    )

    budget = _extract_budget(msg)
    category, use_case = _detect_category(msg)

    # ── SHORT ANSWER DETECTION ────────────────────────────────────────────────
    # If message is very short (≤5 words) and maps to a clarification answer,
    # use the prior category from history
    msg_stripped = msg.strip()
    if len(msg_stripped.split()) <= 5 and category in ("other", "unknown", None):
        # Check direct clarification answer table
        if msg_stripped in CLARIFICATION_ANSWERS:
            cat_hint, uc_hint = CLARIFICATION_ANSWERS[msg_stripped]
            if cat_hint:
                category = cat_hint
            elif uc_hint:
                # Try to get category from history
                prior_cat = _extract_prior_category_from_history(conversation_history)
                if prior_cat:
                    category = prior_cat
            if uc_hint:
                use_case = uc_hint
        else:
            # Try history-based resolution
            prior_cat = _extract_prior_category_from_history(conversation_history)
            if prior_cat:
                category = prior_cat
                # Re-extract use_case for the resolved category
                _, use_case = _detect_category(f"{msg_stripped} {prior_cat}")
                if not use_case:
                    _, use_case = _detect_category(msg_stripped)

    # If still unknown/other, try the full history for category signals
    if category in ("other", "unknown"):
        category, use_case_from_history = _detect_category(combined)
        if not use_case:
            use_case = use_case_from_history

    readable_category = category.replace("_", " ")
    search_query = (
        f"best {use_case or ''} {readable_category} under {budget} INR".strip()
        if budget
        else f"best {use_case or ''} {readable_category}".strip()
    )
    search_query = " ".join(search_query.split())  # normalise whitespace

    # Direct comparison request
    if is_comparison and category in SUPPORTED_CATEGORIES:
        return {
            "status": "ready",
            "product_category": category,
            "use_case": use_case,
            "budget_inr": budget,
            "clarification_question": None,
            "search_query": user_message,
            "voice_response": "Let me compare these options side by side.",
        }

CONSULTATION_QUESTIONS = {
    "smartphones": [
        ("budget_inr", "What is your budget in INR?"),
        ("camera_priority", "Is high-quality camera a priority for you (Yes/No)?"),
        ("battery_priority", "Do you need a long-lasting battery (Yes/No)?"),
        ("gaming_usage", "Will you use the phone for heavy gaming (Yes/No)?"),
        ("platform_pref", "Do you prefer Android or iPhone?"),
        ("brand_pref", "Any specific brand preference (Samsung, OnePlus, Apple, Google, or none)?")
    ],
    "headphones": [
        ("budget_inr", "What is your budget in INR?"),
        ("type_pref", "Do you prefer wired or wireless headphones?"),
        ("anc_priority", "Is Active Noise Cancellation (ANC) a priority for you (Yes/No)?"),
        ("gaming_music", "Are you primarily using them for gaming or music?")
    ],
    "earbuds": [
        ("budget_inr", "What is your budget in INR?"),
        ("anc_priority", "Is Active Noise Cancellation (ANC) a priority for you (Yes/No)?"),
        ("call_quality", "Do you need high calling quality (Yes/No)?"),
        ("workout_usage", "Will you use them during workouts (Yes/No)?")
    ],
    "smart_tv": [
        ("budget_inr", "What is your budget in INR?"),
        ("screen_size", "What screen size do you prefer — 43, 55, or 65 inch?"),
        ("panel_pref", "Do you prefer OLED or QLED display panel?"),
        ("use_case", "Will you use the TV primarily for gaming or movies?")
    ],
    "video_games": [
        ("platform", "Which gaming platform do you use — PS5, Xbox, Steam, or PC?"),
        ("genre", "What is your preferred genre — RPG, Action, Sports, Horror, or Strategy?"),
        ("multiplayer_pref", "Do you prefer single-player or multiplayer games?")
    ]
}

CONSULTATION_OPTIONS = {
    "budget_inr": ["Under ₹20,000", "Under ₹50,000", "Under ₹90,000", "No Budget Limit"],
    "camera_priority": ["Yes", "No"],
    "battery_priority": ["Yes", "No"],
    "gaming_usage": ["Yes", "No"],
    "platform_pref": ["Android", "iPhone"],
    "brand_pref": ["Samsung", "OnePlus", "Apple", "Google", "No Preference"],
    "type_pref": ["Wired", "Wireless"],
    "anc_priority": ["Yes", "No"],
    "gaming_music": ["Gaming", "Music"],
    "call_quality": ["Yes", "No"],
    "workout_usage": ["Yes", "No"],
    "screen_size": ["43 inch", "55 inch", "65 inch"],
    "panel_pref": ["OLED", "QLED"],
    "use_case": ["Gaming", "Movies"],
    "platform": ["PS5", "Xbox", "Steam", "PC"],
    "genre": ["RPG", "Action", "Sports", "Horror", "Strategy"],
    "multiplayer_pref": ["Single-player", "Multiplayer"]
}

def extract_consultation_data(category: str, messages: list) -> dict:
    data = {}
    combined_text = " ".join(m.get("content", "") for m in messages).lower()
    
    # Extract budget
    budget = _extract_budget(combined_text)
    if budget:
        data["budget_inr"] = budget
        
    if category == "smartphones":
        if any(w in combined_text for w in ["camera", "photo", "photography", "lens"]):
            data["camera_priority"] = "Yes"
        elif "no camera" in combined_text:
            data["camera_priority"] = "No"
            
        if any(w in combined_text for w in ["battery", "mah", "charging", "charger", "backup"]):
            data["battery_priority"] = "Yes"
            
        if "gaming" in combined_text or "game" in combined_text:
            data["gaming_usage"] = "Yes"
        elif "no gaming" in combined_text:
            data["gaming_usage"] = "No"
            
        if "android" in combined_text:
            data["platform_pref"] = "Android"
        elif any(w in combined_text for w in ["iphone", "ios", "apple"]):
            data["platform_pref"] = "iPhone"
            
        brands = ["samsung", "oneplus", "apple", "google", "redmi", "realme", "nothing", "pixel", "iphone"]
        for b in brands:
            if b in combined_text:
                data["brand_pref"] = b.capitalize()
                break
                
    elif category == "headphones":
        if "wired" in combined_text:
            data["type_pref"] = "Wired"
        elif "wireless" in combined_text or "bluetooth" in combined_text:
            data["type_pref"] = "Wireless"
            
        if "anc" in combined_text or "noise cancel" in combined_text:
            data["anc_priority"] = "Yes"
            
        if "gaming" in combined_text:
            data["gaming_music"] = "Gaming"
        elif "music" in combined_text or "song" in combined_text:
            data["gaming_music"] = "Music"
            
    elif category == "earbuds":
        if "anc" in combined_text or "noise cancel" in combined_text:
            data["anc_priority"] = "Yes"
            
        if "call" in combined_text or "mic" in combined_text or "voice" in combined_text:
            data["call_quality"] = "Yes"
            
        if any(w in combined_text for w in ["workout", "gym", "run", "sport", "sweat"]):
            data["workout_usage"] = "Yes"
            
    elif category == "smart_tv":
        sizes = ["43", "55", "65", "75"]
        for s in sizes:
            if s in combined_text or f"{s} inch" in combined_text:
                data["screen_size"] = f"{s} inch"
                break
                
        if "oled" in combined_text:
            data["panel_pref"] = "OLED"
        elif "qled" in combined_text:
            data["panel_pref"] = "QLED"
            
        if "gaming" in combined_text:
            data["use_case"] = "Gaming"
        elif any(w in combined_text for w in ["movie", "cinema", "show", "netflix"]):
            data["use_case"] = "Movies"
            
    elif category == "video_games":
        platforms = ["ps5", "xbox", "steam", "pc"]
        for p in platforms:
            if p in combined_text:
                data["platform"] = p.upper()
                break
                
        genres = ["rpg", "action", "sports", "horror", "strategy", "adventure"]
        for g in genres:
            if g in combined_text:
                data["genre"] = g.upper()
                break
                
        if "multiplayer" in combined_text or "online" in combined_text or "coop" in combined_text:
            data["multiplayer_pref"] = "Multiplayer"
        elif "single-player" in combined_text or "single player" in combined_text or "story mode" in combined_text:
            data["multiplayer_pref"] = "Single-player"
            
    return data

def map_last_answer(category: str, last_question: str, user_answer: str, data: dict):
    q = last_question.lower()
    ans = user_answer.lower().strip()
    
    is_yes = ans in ["yes", "yeah", "yup", "sure", "definitely", "it is", "correct"]
    is_no = ans in ["no", "nah", "nope", "not really", "not needed"]
    
    if category == "smartphones":
        if "camera" in q:
            if is_yes: data["camera_priority"] = "Yes"
            elif is_no: data["camera_priority"] = "No"
        elif "battery" in q:
            if_yes = is_yes
            if is_yes: data["battery_priority"] = "Yes"
            elif is_no: data["battery_priority"] = "No"
        elif "gaming" in q:
            if is_yes: data["gaming_usage"] = "Yes"
            elif is_no: data["gaming_usage"] = "No"
        elif "android" in q:
            if "android" in ans: data["platform_pref"] = "Android"
            elif "iphone" in ans or "ios" in ans: data["platform_pref"] = "iPhone"
        elif "brand" in q:
            if "none" not in ans and "no preference" not in ans:
                data["brand_pref"] = user_answer.capitalize()
            else:
                data["brand_pref"] = "None"
            
    elif category == "headphones":
        if "wired" in q:
            if "wired" in ans: data["type_pref"] = "Wired"
            elif "wireless" in ans: data["type_pref"] = "Wireless"
        elif "anc" in q or "noise" in q:
            if is_yes: data["anc_priority"] = "Yes"
            elif is_no: data["anc_priority"] = "No"
        elif "gaming or music" in q:
            if "gaming" in ans: data["gaming_music"] = "Gaming"
            elif "music" in ans: data["gaming_music"] = "Music"
            
    elif category == "earbuds":
        if "anc" in q or "noise" in q:
            if is_yes: data["anc_priority"] = "Yes"
            elif is_no: data["anc_priority"] = "No"
        elif "calling" in q or "mic" in q:
            if is_yes: data["call_quality"] = "Yes"
            elif is_no: data["call_quality"] = "No"
        elif "workout" in q:
            if is_yes: data["workout_usage"] = "Yes"
            elif is_no: data["workout_usage"] = "No"
            
    elif category == "smart_tv":
        if "size" in q:
            data["screen_size"] = user_answer
        elif "oled" in q or "qled" in q:
            if "oled" in ans: data["panel_pref"] = "OLED"
            elif "qled" in ans: data["panel_pref"] = "QLED"
        elif "gaming or movies" in q:
            if "gaming" in ans: data["use_case"] = "Gaming"
            elif "movies" in ans or "movie" in ans: data["use_case"] = "Movies"
            
    elif category == "video_games":
        if "platform" in q:
            data["platform"] = user_answer.upper()
        elif "genre" in q:
            data["genre"] = user_answer.upper()
        elif "single-player" in q or "multiplayer" in q:
            if "multiplayer" in ans: data["multiplayer_pref"] = "Multiplayer"
            elif "single" in ans or "single-player" in ans: data["multiplayer_pref"] = "Single-player"

def run_consultation_flow(user_message: str, conversation_history: list) -> dict:
    """Consutes the user step-by-step for the specified criteria before recommending products."""
    msg = user_message.lower().strip()
    
    # 1. Determine active category
    category, _ = _detect_category(msg)
    if category in ("other", "unknown", None):
        # Scan history for category
        for item in reversed(conversation_history):
            h_cat, _ = _detect_category(item.get("content", ""))
            if h_cat not in ("other", "unknown", None):
                category = h_cat
                break
                
    if category not in SUPPORTED_CATEGORIES:
        category = "smartphones" # Safe fallback
        
    # We do not have consultation questions for gaming_laptop, use smartphones/similar default
    consult_category = category
    if category == "gaming_laptop":
        consult_category = "smartphones"
        
    # 2. Extract values from history
    messages_pool = conversation_history + [{"role": "user", "content": user_message}]
    data = extract_consultation_data(consult_category, messages_pool)
    
    # 3. Check last assistant question and map direct answer
    last_assistant_question = ""
    for item in reversed(conversation_history):
        if item.get("role") == "model":
            last_assistant_question = item.get("content", "")
            break
            
    if last_assistant_question:
        map_last_answer(consult_category, last_assistant_question, user_message, data)
        
    # 4. Find first missing field
    questions = CONSULTATION_QUESTIONS.get(consult_category, [])
    missing_field = None
    next_question = None
    
    for field, q_text in questions:
        if field not in data:
            missing_field = field
            next_question = q_text
            break
            
    # 5. If there is a missing field, stay in need_clarification
    if missing_field:
        return {
            "status": "need_clarification",
            "product_category": category,
            "use_case": data.get("use_case") or data.get("genre") or data.get("gaming_music") or None,
            "budget_inr": data.get("budget_inr"),
            "clarification_question": next_question,
            "search_query": None,
            "voice_response": next_question,
            "options": CONSULTATION_OPTIONS.get(missing_field, ["Yes", "No"])
        }
        
    # 6. All fields gathered -> Ready!
    use_case = data.get("use_case") or data.get("genre") or data.get("gaming_music") or data.get("camera_priority") or "general"
    budget = data.get("budget_inr")
    
    search_query = f"best smartphones under {budget} INR" if category == "smartphones" else f"best {category.replace('_', ' ')}"
    if budget:
        search_query += f" under {budget} INR"
        
    return {
        "status": "ready",
        "product_category": category,
        "use_case": use_case,
        "budget_inr": budget,
        "clarification_question": None,
        "search_query": search_query,
        "voice_response": f"Excellent! I have collected your preferences. Let me find the perfect {category.replace('_', ' ')}s matching your criteria."
    }

async def process_user_intent(user_message: str, conversation_history: list = []) -> dict:
    """Return structured intent, using Category Consultation Flow Engine."""
    return run_consultation_flow(user_message, conversation_history)
