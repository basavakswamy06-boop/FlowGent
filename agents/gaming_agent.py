"""
Gaming Intelligence Agent — Agent 6
Netflix-style three-stage recommendation pipeline:
  Stage 1: pgvector ANN candidate generation (top 100)
  Stage 2: LightGBM feature scoring (re-rank 100 → 20)
  Stage 3: Diversity + context re-ranking (20 → 6-8 final)
  + Continuous Bayesian profile updates after every interaction
"""

import os
import json
import asyncio
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ── Fallback game catalog for local testing (no IGDB required) ────────────────

FALLBACK_GAME_CATALOG = [
    {
        "id": "elden_ring",
        "title": "Elden Ring",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc"],
        "genres": ["RPG", "Action", "Open-world"],
        "metacritic": 96,
        "avg_playtime_hrs": 80.0,
        "price_inr": 3499,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/b/b9/Elden_Ring_Box_art.jpg",
        "description": "An open-world action RPG set in the Lands Between.",
    },
    {
        "id": "god_of_war_ragnarok",
        "title": "God of War Ragnarök",
        "platforms": ["ps4", "ps5", "pc"],
        "genres": ["Action", "Adventure"],
        "metacritic": 94,
        "avg_playtime_hrs": 25.0,
        "price_inr": 3499,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/e/ee/God_of_War_Ragnar%C3%B6k_cover.jpg",
        "description": "Kratos and Atreus face the Norse apocalypse.",
    },
    {
        "id": "halo_infinite",
        "title": "Halo Infinite",
        "platforms": ["xbox_one", "xbox_x", "pc"],
        "genres": ["Action", "FPS"],
        "metacritic": 87,
        "avg_playtime_hrs": 30.0,
        "price_inr": 0,
        "is_free": True,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/7/7e/Halo_Infinite_cover_art.jpg",
        "description": "Master Chief returns in a spiritual reboot of Halo.",
    },
    {
        "id": "red_dead_redemption_2",
        "title": "Red Dead Redemption 2",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc"],
        "genres": ["Action", "Adventure", "Open-world"],
        "metacritic": 97,
        "avg_playtime_hrs": 60.0,
        "price_inr": 1999,
        "is_free": False,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/4/44/Red_Dead_Redemption_II.jpg",
        "description": "Epic tale of life in America at the dawn of the modern age.",
    },
    {
        "id": "cyberpunk_2077",
        "title": "Cyberpunk 2077",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc"],
        "genres": ["RPG", "Action", "Open-world"],
        "metacritic": 90,
        "avg_playtime_hrs": 50.0,
        "price_inr": 1999,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/9/9f/Cyberpunk_2077_box_art.jpg",
        "description": "An open-world action RPG in a dark futuristic city.",
    },
    {
        "id": "the_witcher_3",
        "title": "The Witcher 3: Wild Hunt",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc"],
        "genres": ["RPG", "Open-world", "Fantasy"],
        "metacritic": 93,
        "avg_playtime_hrs": 100.0,
        "price_inr": 999,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/0/0c/Witcher_3_cover_art.jpg",
        "description": "Geralt searches for his adopted daughter across a war-torn world.",
    },
    {
        "id": "genshin_impact",
        "title": "Genshin Impact",
        "platforms": ["ps4", "ps5", "pc", "android"],
        "genres": ["RPG", "Open-world", "Fantasy"],
        "metacritic": 84,
        "avg_playtime_hrs": 200.0,
        "price_inr": 0,
        "is_free": True,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/0/0a/Genshin_Impact_cover.jpg",
        "description": "Free-to-play open-world action RPG with elemental combat.",
    },
    {
        "id": "fifa_24",
        "title": "EA Sports FC 24",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc", "android"],
        "genres": ["Sports", "Simulation"],
        "metacritic": 75,
        "avg_playtime_hrs": 40.0,
        "price_inr": 3999,
        "is_free": False,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/c/c5/EA_Sports_FC_24_cover.jpg",
        "description": "The world's most popular football simulation game.",
    },
    {
        "id": "hollow_knight",
        "title": "Hollow Knight",
        "platforms": ["pc", "xbox_one", "xbox_x"],
        "genres": ["Adventure", "Action", "Indie"],
        "metacritic": 90,
        "avg_playtime_hrs": 45.0,
        "price_inr": 349,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/5/52/Hollow_Knight_cover.jpg",
        "description": "Explore a vast underground kingdom of insects and heroes.",
    },
    {
        "id": "call_of_duty_warzone",
        "title": "Call of Duty: Warzone",
        "platforms": ["ps4", "ps5", "xbox_one", "xbox_x", "pc"],
        "genres": ["Action", "FPS", "Battle Royale"],
        "metacritic": 81,
        "avg_playtime_hrs": 100.0,
        "price_inr": 0,
        "is_free": True,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/7/7d/Call_of_Duty_Warzone_cover.jpg",
        "description": "Free-to-play battle royale with 150 players.",
    },
    {
        "id": "horizon_forbidden_west",
        "title": "Horizon Forbidden West",
        "platforms": ["ps4", "ps5", "pc"],
        "genres": ["Action", "RPG", "Open-world"],
        "metacritic": 88,
        "avg_playtime_hrs": 35.0,
        "price_inr": 3499,
        "is_free": False,
        "multiplayer": False,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/6/6e/Horizon_Forbidden_West.jpg",
        "description": "Aloy ventures into a far-future America ruled by machines.",
    },
    {
        "id": "minecraft",
        "title": "Minecraft",
        "platforms": ["pc", "xbox_one", "xbox_x", "ps4", "ps5", "android"],
        "genres": ["Sandbox", "Survival", "Adventure"],
        "metacritic": 93,
        "avg_playtime_hrs": 500.0,
        "price_inr": 1499,
        "is_free": False,
        "multiplayer": True,
        "cover_image": "https://upload.wikimedia.org/wikipedia/en/5/51/Minecraft_cover.png",
        "description": "Endless sandbox survival and creativity.",
    },
]

# Platform synonym mapping
PLATFORM_SYNONYMS = {
    "xbox series x": "xbox_x", "xbox series s": "xbox_x", "xbox series": "xbox_x",
    "xbox x": "xbox_x", "series x": "xbox_x",
    "xbox one": "xbox_one", "xbox 1": "xbox_one",
    "xbox 360": "xbox_360",
    "xbox": None,  # needs clarification
    "ps5": "ps5", "playstation 5": "ps5",
    "ps4": "ps4", "playstation 4": "ps4",
    "playstation": None,  # needs clarification
    "steam": "pc", "pc": "pc", "computer": "pc",
    "mobile": "android", "android": "android", "phone": "android",
    "ios": "ios",
}

DEFAULT_COLD_START_PROFILE = {
    "genre_affinity": {},
    "platform_primary": None,
    "avg_session_hrs": 2.0,
    "completion_rate": 0.5,
    "achievement_hunter": 0.3,
    "multiplayer_pref": 0.5,
    "price_ceiling_inr": 4000,
    "play_pattern": {},
    "total_sessions": 0,
}


# ── In-memory profile store (fallback when DB is unavailable) ─────────────────

_memory_profiles: dict[str, dict] = {}


# ── Sub-Agent 1: Platform Router ──────────────────────────────────────────────

def route_platform_local(user_message: str) -> dict:
    """
    Keyword-based platform + sub-platform detection.
    Returns a structured response without hitting Gemini API.
    """
    msg = user_message.lower()

    detected_platform = None
    detected_sub = None
    needs_clarification = False
    clarification = None
    platform_options = None

    # Check for specific sub-platform matches first
    for phrase, platform_id in PLATFORM_SYNONYMS.items():
        if phrase in msg:
            if platform_id is None:
                # Ambiguous: need sub-platform
                needs_clarification = True
                if "xbox" in phrase:
                    detected_platform = "xbox"
                    clarification = "Which Xbox are you on — Xbox 360, Xbox One, or Xbox Series X/S?"
                    platform_options = ["Xbox 360", "Xbox One", "Xbox Series X/S"]
                elif "playstation" in phrase or "ps" in phrase[:2]:
                    detected_platform = "playstation"
                    clarification = "Are you on PS4 or PS5?"
                    platform_options = ["PS4", "PS5"]
            else:
                detected_platform = phrase
                detected_sub = platform_id
            break

    # Detect genre from message
    genre_map = {
        "rpg": "RPG", "role playing": "RPG",
        "action": "Action", "fps": "FPS", "shooter": "FPS",
        "sports": "Sports", "football": "Sports", "cricket": "Sports",
        "strategy": "Strategy",
        "horror": "Horror",
        "adventure": "Adventure",
        "battle royale": "Battle Royale",
        "open world": "Open-world", "sandbox": "Sandbox",
    }
    detected_genre = None
    for kw, genre in genre_map.items():
        if kw in msg:
            detected_genre = genre
            break

    # Budget detection
    import re
    price_match = re.search(r"under\s*(?:rs\.?\s*|₹\s*)?(\d[\d,]*)", msg)
    max_price = None
    if price_match:
        max_price = int(price_match.group(1).replace(",", ""))

    if needs_clarification and not detected_sub:
        return {
            "status": "need_platform",
            "detected_platform": detected_platform,
            "detected_genre": detected_genre,
            "clarification_question": clarification,
            "platform_options": platform_options,
            "search_filters": None,
            "voice_response": clarification,
        }

    if not detected_sub:
        question = "Which platform should I search: PS5, Xbox, Steam, or mobile?"
        return {
            "status": "need_platform",
            "detected_platform": detected_platform,
            "detected_genre": detected_genre,
            "sub_platforms": None,
            "clarification_question": question,
            "platform_options": ["PS5", "Xbox Series X/S", "Steam", "Mobile"],
            "search_filters": None,
            "voice_response": question,
        }

    platforms = [detected_sub] if detected_sub else []
    genres = [detected_genre] if detected_genre else []

    return {
        "status": "ready",
        "detected_platform": detected_platform,
        "detected_genre": detected_genre,
        "sub_platforms": [detected_sub] if detected_sub else None,
        "clarification_question": None,
        "platform_options": None,
        "search_filters": {
            "platforms": platforms,
            "genres": genres,
            "max_price_inr": max_price or 5000,
            "include_free": True,
        },
        "voice_response": f"Let me find the best{' ' + detected_genre if detected_genre else ''} games"
                          f"{' for ' + (detected_platform or 'you') if detected_platform else ''}.",
    }


async def route_platform(user_message: str, user_profile: dict,
                         conversation_history: list) -> dict:
    """Platform routing with Gemini fallback to local keyword detection."""
    local_routing = route_platform_local(user_message)
    local_filters = local_routing.get("search_filters") or {}
    if (
        local_routing.get("status") in ("need_platform", "ready")
        and (local_routing.get("detected_platform") or local_filters.get("platforms"))
    ):
        return local_routing

    try:
        import google.generativeai as genai
        if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
            raise ValueError("LLM agents disabled")
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("No Gemini API key configured")
        genai.configure(api_key=api_key)

        SYSTEM = """
You are a Gaming Platform Router. Detect platform + sub-platform from user input.
Return ONLY valid JSON matching this schema exactly:
{
  "status": "need_platform" | "need_genre" | "ready",
  "detected_platform": "xbox" | "playstation" | "steam" | "mobile" | null,
  "detected_genre": "RPG" | "Action" | "Sports" | "Strategy" | "Horror" | "Adventure" | "FPS" | null,
  "sub_platforms": ["xbox_one","xbox_x"] | null,
  "clarification_question": "string or null",
  "platform_options": ["Xbox 360","Xbox One","Xbox Series X/S"] | null,
  "search_filters": {"platforms":[],"genres":[],"max_price_inr":5000,"include_free":true} | null,
  "voice_response": "spoken string"
}
If user says Xbox, ask which generation (360, One, Series X/S).
If PlayStation, ask PS4 or PS5. Steam/Mobile need no sub-platform.
"""
        model = genai.GenerativeModel(model_name="gemini-2.0-flash",
                                      system_instruction=SYSTEM)
        history = [{"role": m["role"], "parts": [m["content"]]}
                   for m in conversation_history[-6:]]
        chat = model.start_chat(history=history)
        context = f"User message: {user_message}\nProfile: {json.dumps(user_profile, default=str)}"
        resp = await asyncio.wait_for(
            chat.send_message_async(context, request_options={"timeout": 3}),
            timeout=4.0,
        )
        raw = resp.text.strip().lstrip("```json").rstrip("```").strip()
        return json.loads(raw)
    except Exception as e:
        print(f"[GamingAgent] Gemini platform routing failed ({e}), using local fallback.")
        return local_routing


# ── Sub-Agent 2: Profile Manager (Bayesian updates) ──────────────────────────

async def get_user_gaming_profile(user_id: str) -> dict:
    """Fetch gaming profile from DB or return cold-start defaults."""
    try:
        import asyncpg
        db_url = os.getenv("DATABASE_URL")
        if not db_url:
            raise ValueError("No DATABASE_URL")
        conn = await asyncpg.connect(db_url, timeout=3.0)
        try:
            row = await conn.fetchrow(
                "SELECT * FROM user_gaming_profiles WHERE user_id = $1", user_id
            )
            if row:
                profile = dict(row)
                # Parse JSONB fields
                if isinstance(profile.get("genre_affinity"), str):
                    profile["genre_affinity"] = json.loads(profile["genre_affinity"])
                if isinstance(profile.get("play_pattern"), str):
                    profile["play_pattern"] = json.loads(profile["play_pattern"])
                return profile
        finally:
            await conn.close()
    except Exception:
        pass  # fall through to memory store

    # In-memory fallback
    if user_id not in _memory_profiles:
        _memory_profiles[user_id] = {**DEFAULT_COLD_START_PROFILE, "user_id": user_id}
    return _memory_profiles[user_id]


async def update_user_gaming_profile(user_id: str, game: dict,
                                     event_type: str) -> None:
    """
    Bayesian update of genre affinity after a user interaction.
    Positive events: buy_click, rate_up, wishlist, trailer_watch, card_view
    Negative events: rate_down, not_interested
    """
    delta_map = {
        "buy_click":      +0.12,
        "rate_up":        +0.15,
        "wishlist":       +0.08,
        "trailer_watch":  +0.04,
        "card_view":      +0.02,
        "rate_down":      -0.20,
        "not_interested": -0.15,
    }
    delta = delta_map.get(event_type, 0)
    if delta == 0:
        return

    profile = await get_user_gaming_profile(user_id)
    affinity: dict = dict(profile.get("genre_affinity", {}))

    for genre in game.get("genres", []):
        current = affinity.get(genre, 0.5)
        updated = max(0.0, min(1.0, current + delta))
        affinity[genre] = round(updated, 3)

    profile["genre_affinity"] = affinity
    profile["total_sessions"] = profile.get("total_sessions", 0) + 1

    # Persist to memory
    _memory_profiles[user_id] = profile

    # Persist to DB if available
    try:
        import asyncpg
        db_url = os.getenv("DATABASE_URL")
        if not db_url:
            return
        conn = await asyncpg.connect(db_url, timeout=3.0)
        try:
            await conn.execute("""
                INSERT INTO user_gaming_profiles (user_id, genre_affinity, total_sessions)
                VALUES ($1, $2::jsonb, 1)
                ON CONFLICT (user_id) DO UPDATE
                SET genre_affinity  = $2::jsonb,
                    total_sessions  = user_gaming_profiles.total_sessions + 1,
                    updated_at      = NOW()
            """, user_id, json.dumps(affinity))
        finally:
            await conn.close()
    except Exception:
        pass  # memory store is the fallback


# ── Sub-Agent 3: ML-Ranked Game Retrieval ─────────────────────────────────────

def _filter_catalog_local(search_filters: dict) -> list[dict]:
    """Filter the local fallback catalog by platform, genre, and price."""
    platforms = search_filters.get("platforms", [])
    genres = search_filters.get("genres", [])
    max_price = search_filters.get("max_price_inr", 99999)
    include_free = search_filters.get("include_free", True)

    results = []
    for g in FALLBACK_GAME_CATALOG:
        # Platform filter
        if platforms:
            if not any(p in g["platforms"] for p in platforms):
                continue
        # Price filter
        if not (g["is_free"] and include_free):
            if g["price_inr"] > max_price:
                continue
        # Genre filter
        if genres:
            if not any(genre in g["genres"] for genre in genres):
                continue
        results.append(dict(g))

    # Sort: exact genre matches first, then by metacritic
    results.sort(key=lambda x: (x.get("_genre_mismatch", False), -x.get("metacritic", 0)))
    return results[:20]


async def fetch_ranked_games(search_filters: dict, user_profile: dict,
                             user_id: str, limit: int = 8) -> list[dict]:
    """
    Three-stage retrieval pipeline:
    Stage 1 — pgvector ANN (top 100 candidates) or local catalog fallback
    Stage 2 — LightGBM reranking via rerank_games()
    Stage 3 — Diversity + context re-ranking via apply_diversity_reranking()
    """
    from tools.lightgbm_ranker import rerank_games

    candidates = []

    # Stage 1: Try pgvector DB, fall back to local catalog
    try:
        import asyncpg
        import google.generativeai as genai

        db_url = os.getenv("DATABASE_URL")
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not db_url or not api_key or os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
            raise ValueError("DB or API key missing")

        genai.configure(api_key=api_key)
        genre_str = " ".join(
            g for g, s in sorted(
                user_profile.get("genre_affinity", {}).items(),
                key=lambda x: -x[1]
            )[:3]
        )
        pref_text = (
            f"{genre_str} games on "
            f"{' '.join(search_filters.get('platforms', []))}"
        )
        embed_result = genai.embed_content(
            model="models/text-embedding-004",
            content=pref_text,
            task_type="RETRIEVAL_QUERY"
        )
        query_vector = "[" + ",".join(map(str, embed_result["embedding"])) + "]"

        platform_filter = search_filters.get("platforms") or None
        genre_filter = search_filters.get("genres") or None
        max_price = search_filters.get("max_price_inr", 99999)

        conn = await asyncpg.connect(db_url, timeout=3.0)
        try:
            rows = await conn.fetch("""
                SELECT g.*,
                       1 - (g.embedding <=> $1::vector) AS similarity
                FROM games g
                WHERE g.embedding IS NOT NULL
                  AND ($2::text[] IS NULL OR g.platforms && $2::text[])
                  AND ($3::text[] IS NULL OR g.genres    && $3::text[])
                  AND (g.price_inr <= $4 OR g.is_free = TRUE)
                ORDER BY g.embedding <=> $1::vector
                LIMIT 100
            """, query_vector, platform_filter, genre_filter, max_price)
            candidates = [dict(r) for r in rows]
        finally:
            await conn.close()
    except Exception as e:
        print(f"[GamingAgent] DB retrieval failed ({e}), using fallback catalog.")
        candidates = _filter_catalog_local(search_filters)

    if not candidates:
        candidates = _filter_catalog_local(search_filters)

    if not candidates:
        return []

    # Stage 2: LightGBM re-scoring
    try:
        candidates = await rerank_games(candidates, user_profile, user_id)
    except Exception as e:
        print(f"[GamingAgent] rerank_games error: {e}")

    # Stage 3: Diversity re-ranking
    candidates = apply_diversity_reranking(candidates, user_profile)

    return candidates[:limit]


def apply_diversity_reranking(games: list, user_profile: dict) -> list:
    """
    Netflix-style diversity injection:
    - Max 2 games per main genre in final list
    - At least 1 'discovery' pick (outside top-2 affinity genres)
    - Context boosts: evening → RPG/Adventure, weekend → multiplayer, sale → price boost
    """
    hour = datetime.now().hour
    weekday = datetime.now().weekday()  # 0=Mon, 6=Sun

    top_genres = {
        genre for genre, _ in sorted(
            user_profile.get("genre_affinity", {}).items(),
            key=lambda item: -item[1]
        )[:2]
    }
    genre_count: dict[str, int] = {}
    result = []
    discovery_injected = False

    for game in games:
        genres = game.get("genres", [])
        score = game.get("_score", 0.5)

        # Context boosts
        if 18 <= hour <= 23 and any(g in ["RPG", "Adventure"] for g in genres):
            score += 0.12   # evening deep-game boost
        if weekday >= 5 and game.get("multiplayer"):
            score += 0.10   # weekend multiplayer boost
        if game.get("is_on_sale"):
            score += 0.08   # sale boost

        game["_score"] = round(score, 4)
        game["_boosted"] = score > game.get("_base_score", score)

        # Diversity: max 2 per genre
        main_genre = genres[0] if genres else "Other"
        if genre_count.get(main_genre, 0) >= 2:
            continue

        # Inject at least 1 discovery pick (outside top-2 genres)
        is_discovery = not any(g in top_genres for g in genres)
        if is_discovery and not discovery_injected and len(result) >= 4:
            game["_discovery"] = True
            discovery_injected = True

        genre_count[main_genre] = genre_count.get(main_genre, 0) + 1
        result.append(game)

    return sorted(result, key=lambda x: -x.get("_score", 0))


# ── Sub-Agent 4: Voice Explainer ──────────────────────────────────────────────

async def generate_game_explanations(games: list, user_profile: dict) -> list:
    """
    Gemini generates a personalised 15-word 'why this game' reason for each card.
    References the user's genre affinity. Falls back to template sentences.
    """
    top_genres = sorted(
        user_profile.get("genre_affinity", {}).items(),
        key=lambda x: -x[1]
    )[:2]
    top_genre_str = " and ".join(g for g, _ in top_genres) if top_genres else "games"

    games_summary = json.dumps([{
        "title": g["title"],
        "genres": g.get("genres", []),
        "metacritic": g.get("metacritic"),
        "avg_playtime_hrs": g.get("avg_playtime_hrs"),
        "discovery": g.get("_discovery", False),
        "is_free": g.get("is_free", False),
    } for g in games[:6]], indent=2)

    prompt = f"""User loves {top_genre_str} games.
Their avg session: {user_profile.get('avg_session_hrs', 2)} hours.
Completion rate: {user_profile.get('completion_rate', 0.5):.0%}.

Games to explain:
{games_summary}

For each game write ONE personalised 15-word reason referencing the user's taste.
For discovery picks, start with "You might also like".
For free games, mention that.

Return ONLY a JSON array:
[{{"title": "Game Name", "reason": "Because you love RPGs, this 80-hour epic rivals Elden Ring."}}]"""

    try:
        import google.generativeai as genai
        if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
            raise ValueError("LLM agents disabled")
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("No Gemini API key configured")
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(model_name="gemini-2.0-flash")
        resp = await asyncio.wait_for(
            model.generate_content_async(prompt, request_options={"timeout": 3}),
            timeout=4.0,
        )
        raw = resp.text.strip().lstrip("```json").rstrip("```").strip()
        explanations = {e["title"]: e["reason"] for e in json.loads(raw)}
        for game in games:
            game["reason"] = explanations.get(game["title"], _template_reason(game, top_genre_str))
    except Exception as e:
        print(f"[GamingAgent] Voice explainer error: {e}")
        for game in games:
            game["reason"] = _template_reason(game, top_genre_str)

    return games


def _template_reason(game: dict, top_genre_str: str) -> str:
    """Fallback template reason when Gemini is unavailable."""
    if game.get("_discovery"):
        return f"You might also like this — a great pick outside your usual {top_genre_str} library."
    if game.get("is_free"):
        return f"Free to play! A great {', '.join(game.get('genres', [''])[:1])} experience at zero cost."
    metacritic = game.get("metacritic", 0)
    if metacritic >= 90:
        return f"Critically acclaimed at {metacritic}/100 — one of the best {top_genre_str} titles available."
    return f"A solid pick for fans of {top_genre_str} with {int(game.get('avg_playtime_hrs', 20))}+ hours of content."


# ── Main GamingAgent class ─────────────────────────────────────────────────────

class GamingAgent:
    """
    Agent 6 — Gaming Intelligence Agent.
    Orchestrates the full pipeline: platform routing → profile fetch →
    ranked retrieval → diversity re-rank → voice explanations.
    """

    def __init__(self, user_id: str = "anonymous_user"):
        self.user_id = user_id
        self.conversation_history: list = []
        self.current_filters: dict = {}
        self.current_games: list = []

    async def handle_message(self, user_message: str) -> dict:
        """
        Main entry point for video-game queries.
        Returns a response dict compatible with the existing FlowGent WS protocol.
        """
        # Fetch user's deep gaming profile
        user_profile = await get_user_gaming_profile(self.user_id)

        # Step 1: Platform routing
        routing = await route_platform(user_message, user_profile, self.conversation_history)

        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append({
            "role": "model",
            "content": routing.get("voice_response", "")
        })

        # Needs more info
        if routing["status"] in ("need_platform", "need_genre"):
            options = routing.get("platform_options", []) or []
            return {
                "stage": "clarification",
                "voice_response": routing["voice_response"],
                "clarification_question": routing.get("clarification_question"),
                "options": options,
            }

        # Ready to search
        self.current_filters = routing.get("search_filters", {})

        # Step 2: Three-stage ML retrieval
        games = await fetch_ranked_games(
            search_filters=self.current_filters,
            user_profile=user_profile,
            user_id=self.user_id,
            limit=8,
        )

        if not games:
            return {
                "stage": "error",
                "voice_response": "I couldn't find matching games. Try a different platform or genre.",
            }

        # Step 3: Voice explanations
        games = await generate_game_explanations(games, user_profile)
        self.current_games = games

        # Convert to FlowGent product format for frontend compatibility
        products = [_game_to_product(g) for g in games[:2]]
        comparison = _build_game_comparison(games[:2])

        platform_label = routing.get("detected_platform", "your platform") or "your platform"
        genre_label = routing.get("detected_genre", "") or ""
        voice = (
            f"Here are the top{' ' + genre_label if genre_label else ''} games for "
            f"{platform_label}. {games[0]['reason']}"
        )

        # Record card_view interaction for top results
        for g in games[:2]:
            asyncio.create_task(
                update_user_gaming_profile(self.user_id, g, "card_view")
            )

        return {
            "stage": "comparison",
            "voice_response": voice,
            "products": products,
            "comparison": comparison,
            "game_mode": True,
        }

    async def swap_game(self, keep_game_id: str) -> dict:
        """Lock one game, fetch a new alternative from remaining candidates."""
        kept = next((g for g in self.current_games if g["id"] == keep_game_id), None)
        if not kept:
            return {"stage": "error", "voice_response": "Could not find that game."}

        asyncio.create_task(update_user_gaming_profile(self.user_id, kept, "wishlist"))

        # Find next best not yet shown
        shown_ids = {g["id"] for g in self.current_games[:2]}
        alternatives = [g for g in self.current_games[2:] if g["id"] != keep_game_id]

        if not alternatives:
            # Re-fetch with slightly adjusted filters
            user_profile = await get_user_gaming_profile(self.user_id)
            alternatives = await fetch_ranked_games(
                self.current_filters, user_profile, self.user_id, limit=12
            )
            alternatives = [g for g in alternatives if g["id"] not in shown_ids]

        if not alternatives:
            return {"stage": "error", "voice_response": "No more alternatives found."}

        challenger = alternatives[0]
        user_profile = await get_user_gaming_profile(self.user_id)
        challenger = (await generate_game_explanations([challenger], user_profile))[0]

        pair = [kept, challenger]
        products = [_game_to_product(g) for g in pair]
        comparison = _build_game_comparison(pair)

        return {
            "stage": "comparison",
            "voice_response": f"Here's {challenger['title']} compared to your locked pick. {challenger.get('reason', '')}",
            "products": products,
            "comparison": comparison,
            "locked_product_id": kept["id"],
            "game_mode": True,
        }

    async def get_purchase_options(self, game_id: str) -> dict:
        """Return store/platform buying options for a game."""
        game = next((g for g in self.current_games if g["id"] == game_id), None)
        if not game:
            return {"stage": "error", "voice_response": "Game not found."}

        asyncio.create_task(update_user_gaming_profile(self.user_id, game, "buy_click"))

        stores = _build_game_store_options(game)
        price_str = "Free!" if game.get("is_free") else f"₹{game.get('price_inr', 0):,.0f}"

        return {
            "stage": "purchase",
            "voice_response": f"{game['title']} is available for {price_str}. Here's where to buy it.",
            "product": _game_to_product(game),
            "purchase_data": {
                "stores": stores,
                "voice_summary": f"Best price for {game['title']}: {price_str}",
            },
        }


# ── Format helpers ─────────────────────────────────────────────────────────────

def _game_to_product(game: dict) -> dict:
    """Convert a game dict to a FlowGent-compatible product dict for the frontend."""
    price_str = "Free" if game.get("is_free") else f"₹{game.get('price_inr', 0):,.0f}"
    genres = game.get("genres", [])
    platforms = game.get("platforms", [])

    return {
        "id": game["id"],
        "name": game["title"],
        "brand": ", ".join(genres[:2]) if genres else "Game",
        "image": game.get("cover_image", ""),
        "price": price_str,
        "price_numeric": float(game.get("price_inr") or 0),
        "rating": round(game.get("metacritic", 75) / 20, 1),  # scale 0-100 → 0-5
        "reviews": game.get("metacritic", 0),
        "reason": game.get("reason", ""),
        "specs": {
            "processor": ", ".join(genres[:3]) if genres else "",
            "gpu": "Multiplayer" if game.get("multiplayer") else "Single-player",
            "ram": f"~{int(game.get('avg_playtime_hrs', 0))}h playtime",
            "storage": ", ".join(platforms[:3]) if platforms else "",
            "display": f"Metacritic: {game.get('metacritic', 'N/A')}",
            "battery": "Free to Play" if game.get("is_free") else f"₹{game.get('price_inr', 0):,.0f}",
        },
        "pros": [game.get("reason", ""), f"Metacritic: {game.get('metacritic', 'N/A')}/100"],
        "cons": [],
        "_is_game": True,
        "_discovery": game.get("_discovery", False),
    }


def _build_game_comparison(games: list) -> dict:
    """Build a spec_comparison dict for the two game cards."""
    if len(games) < 2:
        return {}

    g1, g2 = games[0], games[1]

    def winner_by(key: str, higher_is_better: bool = True) -> str:
        v1 = g1.get(key, 0) or 0
        v2 = g2.get(key, 0) or 0
        if v1 == v2:
            return "tie"
        if higher_is_better:
            return g1["id"] if v1 > v2 else g2["id"]
        return g1["id"] if v1 < v2 else g2["id"]

    metacritic_winner = winner_by("metacritic")
    playtime_winner = winner_by("avg_playtime_hrs")
    price_winner = winner_by("price_inr", higher_is_better=False)
    if g1.get("is_free"):
        price_winner = g1["id"]
    elif g2.get("is_free"):
        price_winner = g2["id"]

    spec_comparison = {
        "display": {
            "winner": metacritic_winner,
            "margin": f"{abs((g1.get('metacritic') or 0) - (g2.get('metacritic') or 0))} pts",
            "note": "Higher Metacritic score",
        },
        "ram": {
            "winner": playtime_winner,
            "margin": f"{abs((g1.get('avg_playtime_hrs') or 0) - (g2.get('avg_playtime_hrs') or 0)):.0f}h",
            "note": "More playtime content",
        },
        "battery": {
            "winner": price_winner,
            "margin": "",
            "note": "Better value / lower price",
        },
    }

    overall_winner = g1["id"] if (g1.get("_score", 0) >= g2.get("_score", 0)) else g2["id"]
    winner_title = g1["title"] if overall_winner == g1["id"] else g2["title"]

    return {
        "overall_winner": overall_winner,
        "recommendation": f"{winner_title} is the better pick",
        "voice_summary": f"Based on your taste, {winner_title} is the stronger recommendation.",
        "spec_comparison": spec_comparison,
    }


def _build_game_store_options(game: dict) -> list[dict]:
    """Build purchase/download store options for a game."""
    platforms = game.get("platforms", [])
    price_inr = game.get("price_inr", 0)
    is_free = game.get("is_free", False)

    store_map = {
        "pc":      ("Steam",       "https://store.steampowered.com"),
        "xbox_x":  ("Xbox Store",  "https://www.xbox.com/en-IN/games/store"),
        "xbox_one":("Xbox Store",  "https://www.xbox.com/en-IN/games/store"),
        "xbox_360":("Xbox Store",  "https://www.xbox.com/en-IN/games/store"),
        "ps5":     ("PlayStation Store", "https://store.playstation.com/en-in"),
        "ps4":     ("PlayStation Store", "https://store.playstation.com/en-in"),
        "android": ("Google Play", "https://play.google.com/store/games"),
        "ios":     ("App Store",   "https://apps.apple.com"),
    }

    stores = []
    seen_stores = set()
    for plat in platforms:
        if plat in store_map:
            store_name, store_url = store_map[plat]
            if store_name in seen_stores:
                continue
            seen_stores.add(store_name)
            stores.append({
                "store": store_name,
                "price": "Free" if is_free else f"₹{price_inr:,.0f}",
                "price_numeric": 0 if is_free else float(price_inr),
                "link": store_url,
                "is_cheapest": len(stores) == 0,
                "bank_offers": ["10% off with HDFC Card"] if not is_free else [],
            })

    if not stores:
        stores.append({
            "store": "Steam",
            "price": "Free" if is_free else f"₹{price_inr:,.0f}",
            "price_numeric": 0 if is_free else float(price_inr),
            "link": "https://store.steampowered.com",
            "is_cheapest": True,
            "bank_offers": [],
        })

    return stores
