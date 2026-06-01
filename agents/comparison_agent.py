import google.generativeai as genai
import os
import json
import asyncio

def get_comparison_model():
    if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
        raise ValueError("LLM agents disabled")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=COMPARISON_SYSTEM_PROMPT
    )

COMPARISON_SYSTEM_PROMPT = """
You are the Comparison Agent for a consumer electronics assistant.

══════════════════════════════════════════════════════════
RULE 1 — CATEGORY-SPECIFIC COMPARISON DIMENSIONS
══════════════════════════════════════════════════════════
Detect the category from the product names and specs provided.
Compare ONLY relevant dimensions — never compare GPU or processor for headphones or TVs.

SMARTPHONES → chipset, ram, storage, display, rear_camera, battery, charging, value_for_money
HEADPHONES  → anc_quality, battery_life, sound_quality, comfort, connectivity, value_for_money
EARBUDS     → anc_quality, battery_buds, battery_case, sound_quality, latency, water_resistance, value_for_money
SMART TV    → panel_quality, resolution, refresh_rate, hdr_support, smart_features, gaming_features, value_for_money
VIDEO GAMES → gameplay, graphics, story, replayability, multiplayer, value_for_money
GAMING LAPTOP → processor, gpu, ram, storage, display, battery, cooling, value_for_money

══════════════════════════════════════════════════════════
RULE 2 — WINNER FORMAT (strict, machine-readable)
══════════════════════════════════════════════════════════
Every spec entry must have exactly:
  "winner": "product_1" | "product_2" | "tie"
  "margin": "slight" | "moderate" | "significant"
  "note": one concise sentence explaining why

══════════════════════════════════════════════════════════
RULE 3 — USE-CASE WEIGHTED RECOMMENDATION
══════════════════════════════════════════════════════════
The user's use case is provided. Weight the overall winner accordingly:
  camera     → rear_camera is the most important spec
  battery    → battery and charging are most important
  anc        → anc_quality is most important
  gaming tv  → refresh_rate and gaming_features are most important
  music      → sound_quality is most important
  value      → value_for_money is most important
  gaming     → gpu / chipset is most important

══════════════════════════════════════════════════════════
OUTPUT FORMAT — return ONLY this JSON, no markdown, no preamble:
══════════════════════════════════════════════════════════
{
  "spec_comparison": {
    "<spec_key_1>": { "winner": "product_1", "margin": "moderate", "note": "Why product 1 wins here" },
    "<spec_key_2>": { "winner": "product_2", "margin": "slight",   "note": "Why product 2 wins here" },
    "value_for_money": { "winner": "...", "margin": "...", "note": "..." }
  },
  "overall_winner": "product_1" | "product_2" | "tie",
  "recommendation": "2-sentence recommendation personalised to the user's stated use case",
  "voice_summary": "3-sentence spoken summary — what each is best for and the final call"
}
"""

# ── Category-aware spec keys ──────────────────────────────────────────────────

CATEGORY_SPEC_KEYS = {
    "smartphones":    ["chipset", "ram", "storage", "display", "rear_camera", "battery", "charging"],
    "headphones":     ["driver", "anc", "battery_life", "connectivity", "sound_quality", "comfort"],
    "earbuds":        ["driver", "anc", "battery_buds", "battery_case", "connectivity", "codecs", "latency"],
    "smart_tv":       ["screen_size", "panel_type", "resolution", "refresh_rate", "hdr_support", "smart_os"],
    "gaming_laptop":  ["processor", "gpu", "ram", "storage", "display", "battery"],
    "video_games":    ["platform", "genre", "developer", "release_year", "online_multiplayer"],
}


def _detect_category_from_products(product_1: dict, product_2: dict) -> str:
    """Infer the product category from specs or product name."""
    for p in [product_1, product_2]:
        cat = p.get("category", "")
        if cat and cat != "general":
            return cat
        specs = p.get("specs", {})
        if "rear_camera" in specs or "chipset" in specs:
            return "smartphones"
        if "anc" in specs or "battery_life" in specs or "driver" in specs:
            name = p.get("name", "").lower()
            if any(w in name for w in ["earbud", "buds", "airpod", "tws"]):
                return "earbuds"
            return "headphones"
        if "panel_type" in specs or "refresh_rate" in specs or "hdr_support" in specs:
            return "smart_tv"
        if "gpu" in specs and ("rtx" in str(specs.get("gpu", "")).lower() or "gtx" in str(specs.get("gpu", "")).lower()):
            return "gaming_laptop"
        if "platform" in specs or "genre" in specs:
            return "video_games"
        # Fall back to name-based detection
        name = p.get("name", "").lower()
        if any(w in name for w in ["iphone", "galaxy s", "pixel", "oneplus", "redmi"]):
            return "smartphones"
        if any(w in name for w in ["earbud", "buds", "airpod", "tws"]):
            return "earbuds"
        if any(w in name for w in ["headphone", "wh-", "qc", "momentum"]):
            return "headphones"
        if any(w in name for w in [" tv", "oled tv", "qled", "bravia"]):
            return "smart_tv"
        if any(w in name for w in ["laptop", "omen", "tuf", "legion", "rog"]):
            return "gaming_laptop"
    return "smartphones"


def _local_comparison_fallback(product_1: dict, product_2: dict, use_case: str) -> dict:
    """
    Category-aware deterministic spec comparison — no API needed.
    """
    p1_id = product_1.get("id", "product_1")
    p2_id = product_2.get("id", "product_2")
    p1_name = product_1.get("name", "Product 1")
    p2_name = product_2.get("name", "Product 2")
    p1_price = product_1.get("price_numeric", 0)
    p2_price = product_2.get("price_numeric", 0)

    specs1 = product_1.get("specs", {})
    specs2 = product_2.get("specs", {})

    category = _detect_category_from_products(product_1, product_2)
    spec_keys = CATEGORY_SPEC_KEYS.get(category, ["display", "battery", "value_for_money"])

    def compare_text_spec(key: str) -> dict:
        v1 = str(specs1.get(key) or "").lower()
        v2 = str(specs2.get(key) or "").lower()
        if not v1 and not v2:
            return {"winner": "tie", "margin": "slight", "note": "Both similar"}
        if not v2:
            return {"winner": p1_id, "margin": "significant", "note": f"{p1_name} has this spec listed"}
        if not v1:
            return {"winner": p2_id, "margin": "significant", "note": f"{p2_name} has this spec listed"}

        # ── SMARTPHONES ────────────────────────────────────────────────────
        if key == "chipset":
            score_map = {
                "a17 pro": 10, "a16": 9, "a15": 8,
                "snapdragon 8 gen 3": 9, "snapdragon 8 gen 2": 8, "snapdragon 8+ gen 1": 7,
                "dimensity 9300": 8, "dimensity 9200": 7,
                "tensor g3": 7, "tensor g2": 6,
                "snapdragon 7s": 5, "snapdragon 7": 5,
                "helio g99": 4, "helio g96": 3,
            }
            s1 = max((v for k, v in score_map.items() if k in v1), default=5)
            s2 = max((v for k, v in score_map.items() if k in v2), default=5)
            if s1 > s2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has a faster chipset"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has a faster chipset"}
            return {"winner": "tie", "margin": "slight", "note": "Both have comparable chipsets"}

        if key == "rear_camera":
            def mp_score(v):
                import re
                nums = re.findall(r"(\d+)\s*mp", v)
                return max(int(n) for n in nums) if nums else 12
            s1, s2 = mp_score(v1), mp_score(v2)
            if s1 > s2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has higher primary resolution ({s1}MP)"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has higher primary resolution ({s2}MP)"}
            return {"winner": "tie", "margin": "slight", "note": "Similar camera resolution"}

        if key == "battery":
            import re
            def mah(v):
                m = re.search(r"(\d+)\s*mah", v)
                return int(m.group(1)) if m else 0
            b1, b2 = mah(v1), mah(v2)
            if b1 > b2 + 100:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has a larger {b1}mAh battery"}
            elif b2 > b1 + 100:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has a larger {b2}mAh battery"}
            return {"winner": "tie", "margin": "slight", "note": "Similar battery capacity"}

        if key == "charging":
            import re
            def watt(v):
                m = re.search(r"(\d+)\s*w", v)
                return int(m.group(1)) if m else 18
            w1, w2 = watt(v1), watt(v2)
            if w1 > w2 + 5:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} charges faster at {w1}W"}
            elif w2 > w1 + 5:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} charges faster at {w2}W"}
            return {"winner": "tie", "margin": "slight", "note": "Similar charging speeds"}

        # ── GAMING LAPTOP ──────────────────────────────────────────────────
        if key == "processor":
            if "i9" in v1 or "ryzen 9" in v1:
                return {"winner": p1_id, "margin": "significant", "note": f"{p1_name} has a more powerful CPU"}
            elif "i9" in v2 or "ryzen 9" in v2:
                return {"winner": p2_id, "margin": "significant", "note": f"{p2_name} has a more powerful CPU"}
            elif ("i7" in v1 or "ryzen 7" in v1) and ("i5" in v2 or "ryzen 5" in v2):
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has a faster CPU tier"}
            elif ("i7" in v2 or "ryzen 7" in v2) and ("i5" in v1 or "ryzen 5" in v1):
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has a faster CPU tier"}
            return {"winner": "tie", "margin": "slight", "note": "Both have comparable CPUs"}

        if key == "gpu":
            def gpu_score(v):
                tiers = {"4090": 9, "4080": 8, "4070": 7, "4060": 6, "4050": 5,
                         "3080": 6, "3070": 5, "3060": 4, "rx 6800": 7, "rx 6700": 6}
                return max((s for k, s in tiers.items() if k in v), default=3)
            s1, s2 = gpu_score(v1), gpu_score(v2)
            if s1 > s2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name}'s GPU is stronger"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name}'s GPU is stronger"}
            return {"winner": "tie", "margin": "slight", "note": "Both have similar GPU power"}

        # ── RAM (shared across categories) ─────────────────────────────────
        if key == "ram":
            def ram_gb(v):
                m = [int(x) for x in v.split() if x.isdigit()]
                return max(m) if m else 0
            r1, r2 = ram_gb(v1), ram_gb(v2)
            if r1 > r2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has {r1}GB vs {r2}GB RAM"}
            elif r2 > r1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has {r2}GB vs {r1}GB RAM"}
            return {"winner": "tie", "margin": "slight", "note": "Both have the same RAM"}

        # ── STORAGE ────────────────────────────────────────────────────────
        if key == "storage":
            def storage_score(v):
                if "2tb" in v or "2 tb" in v: return 2000
                if "1tb" in v or "1 tb" in v: return 1000
                if "512" in v: return 512
                if "256" in v: return 256
                return 128
            s1, s2 = storage_score(v1), storage_score(v2)
            if s1 > s2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has more storage"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has more storage"}
            return {"winner": "tie", "margin": "slight", "note": "Both have the same storage"}

        # ── HEADPHONES / EARBUDS ───────────────────────────────────────────
        if key in ("battery_life", "battery_buds", "battery_case"):
            import re
            nums1 = [int(x) for x in re.findall(r"(\d+)\s*h", v1)]
            nums2 = [int(x) for x in re.findall(r"(\d+)\s*h", v2)]
            t1 = max(nums1) if nums1 else 0
            t2 = max(nums2) if nums2 else 0
            if t1 > t2 + 2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} offers ~{t1}h vs {t2}h battery"}
            elif t2 > t1 + 2:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} offers ~{t2}h vs {t1}h battery"}
            return {"winner": "tie", "margin": "slight", "note": "Similar battery life"}

        if key == "anc":
            anc_premium = ["adaptive", "multipoint", "ldac", "sony", "bose", "custom"]
            s1 = sum(1 for w in anc_premium if w in v1)
            s2 = sum(1 for w in anc_premium if w in v2)
            if s1 > s2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has more advanced ANC features"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has more advanced ANC features"}
            return {"winner": "tie", "margin": "slight", "note": "Both offer comparable ANC"}

        # ── SMART TV ───────────────────────────────────────────────────────
        if key == "panel_type":
            panel_rank = {"oled": 3, "mini led": 2, "qled": 2, "nanocell": 1, "led": 0, "lcd": 0}
            s1 = max((v for k, v in panel_rank.items() if k in v1), default=0)
            s2 = max((v for k, v in panel_rank.items() if k in v2), default=0)
            if s1 > s2:
                return {"winner": p1_id, "margin": "significant", "note": f"{p1_name} has a superior {v1.upper()} panel"}
            elif s2 > s1:
                return {"winner": p2_id, "margin": "significant", "note": f"{p2_name} has a superior {v2.upper()} panel"}
            return {"winner": "tie", "margin": "slight", "note": "Both use similar display technology"}

        if key == "refresh_rate":
            import re
            def hz(v):
                m = re.search(r"(\d+)\s*hz", v)
                return int(m.group(1)) if m else 60
            h1, h2 = hz(v1), hz(v2)
            if h1 > h2:
                return {"winner": p1_id, "margin": "moderate", "note": f"{p1_name} has a smoother {h1}Hz display"}
            elif h2 > h1:
                return {"winner": p2_id, "margin": "moderate", "note": f"{p2_name} has a smoother {h2}Hz display"}
            return {"winner": "tie", "margin": "slight", "note": f"Both run at {h1}Hz"}

        # Generic text comparison
        if v1 and not v2:
            return {"winner": p1_id, "margin": "slight", "note": f"{p1_name} has this listed"}
        if v2 and not v1:
            return {"winner": p2_id, "margin": "slight", "note": f"{p2_name} has this listed"}
        return {"winner": "tie", "margin": "slight", "note": "Both are comparable"}

    # Build spec comparison for this category
    spec_comparison = {}
    for key in spec_keys:
        spec_comparison[key] = compare_text_spec(key)

    # Value for money
    if p1_price and p2_price:
        if p1_price < p2_price * 0.92:
            spec_comparison["value_for_money"] = {
                "winner": p1_id, "margin": "moderate",
                "note": f"{p1_name} delivers more per rupee spent"
            }
        elif p2_price < p1_price * 0.92:
            spec_comparison["value_for_money"] = {
                "winner": p2_id, "margin": "moderate",
                "note": f"{p2_name} delivers more per rupee spent"
            }
        else:
            spec_comparison["value_for_money"] = {
                "winner": "tie", "margin": "slight",
                "note": "Both are similarly priced"
            }
    else:
        spec_comparison["value_for_money"] = {"winner": "tie", "margin": "slight", "note": "Similar value"}

    # Use-case boost: weight the important spec for the use case
    use_case_key_map = {
        "camera": "rear_camera",
        "battery": "battery",
        "anc": "anc",
        "gaming": "gpu" if category == "gaming_laptop" else ("refresh_rate" if category == "smart_tv" else None),
        "music": "anc",   # for headphones anc_quality and sound
        "value": "value_for_money",
    }
    boost_key = use_case_key_map.get((use_case or "").lower())
    if boost_key and boost_key in spec_comparison:
        boosted = spec_comparison[boost_key]
        if boosted["winner"] != "tie":
            # Move that spec to "significant" margin to ensure it influences overall
            spec_comparison[boost_key] = {**boosted, "margin": "significant"}

    # Count wins
    p1_wins = sum(1 for v in spec_comparison.values() if v["winner"] == p1_id)
    p2_wins = sum(1 for v in spec_comparison.values() if v["winner"] == p2_id)

    if p1_wins > p2_wins:
        overall_winner = p1_id
        rec_name, other_name = p1_name, p2_name
    elif p2_wins > p1_wins:
        overall_winner = p2_id
        rec_name, other_name = p2_name, p1_name
    else:
        overall_winner = "tie"
        rec_name, other_name = p1_name, p2_name

    use_context = f" for {use_case}" if use_case else ""
    if overall_winner != "tie":
        wins_count = p1_wins if overall_winner == p1_id else p2_wins
        recommendation = (
            f"The {rec_name} edges ahead in {wins_count} out of {len(spec_comparison)} categories{use_context}. "
            f"Choose {rec_name} for the best overall experience; {other_name} is the alternative."
        )
        voice_summary = (
            f"Based on my analysis{use_context}, the {rec_name} wins overall. "
            f"It leads in key areas relevant to your needs. "
            f"However, if you prefer a different balance, {other_name} is also a great choice."
        )
    else:
        recommendation = (
            f"Both the {p1_name} and {p2_name} are evenly matched{use_context}. "
            f"Choose the {p1_name if p1_price <= p2_price else p2_name} for better value."
        )
        voice_summary = (
            f"It's a very close call between these two. "
            f"The {p1_name} and {p2_name} trade blows across different specs. "
            f"Pick based on your priority{use_context}."
        )

    return {
        "spec_comparison": spec_comparison,
        "overall_winner": overall_winner,
        "recommendation": recommendation,
        "voice_summary": voice_summary,
        "product_1_id": p1_id,
        "product_2_id": p2_id,
    }


async def compare_products(product_1: dict, product_2: dict, use_case: str) -> dict:
    """
    Deep comparison of 2 products. Returns winner per spec + overall recommendation.
    Tries Gemini first; falls back to local deterministic comparison on failure.
    """
    p1_id = product_1.get("id", "product_1")
    p2_id = product_2.get("id", "product_2")
    if p1_id == p2_id:
        raise ValueError("Cannot compare identical products. Product A and Product B must have different IDs.")

    try:
        category = _detect_category_from_products(product_1, product_2)
        prompt = f"""
User's use case: {use_case or 'general'}
Category: {category}

Product 1: {product_1['name']}
Specs: {json.dumps(product_1.get('specs', {}), indent=2)}
Price: {product_1.get('price', 'N/A')} (₹{product_1.get('price_numeric', 'N/A')})

Product 2: {product_2['name']}
Specs: {json.dumps(product_2.get('specs', {}), indent=2)}
Price: {product_2.get('price', 'N/A')} (₹{product_2.get('price_numeric', 'N/A')})

Compare them using ONLY {category}-relevant spec keys and return the JSON.
"""
        model = get_comparison_model()
        response = await asyncio.wait_for(
            model.generate_content_async(prompt, request_options={"timeout": 15.0}),
            timeout=20.0,
        )
        raw = response.text.strip()

        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        result = json.loads(raw)
        result["product_1_id"] = product_1.get("id", "product_1")
        result["product_2_id"] = product_2.get("id", "product_2")
        return result

    except Exception as e:
        print(f"[ComparisonAgent] Falling back to local comparison: {e}")
        return _local_comparison_fallback(product_1, product_2, use_case)
