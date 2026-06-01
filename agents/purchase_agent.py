import google.generativeai as genai
import os
import json
import asyncio
from tools.price_scraper import get_prices_across_stores

def get_purchase_model():
    if os.getenv("ENABLE_LLM_AGENTS", "false").lower() != "true":
        raise ValueError("LLM agents disabled")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=PURCHASE_SYSTEM_PROMPT
    )

PURCHASE_SYSTEM_PROMPT = """
You are the Purchase Routing Agent.
Given price data from multiple stores, create a helpful purchase recommendation.

Return ONLY this JSON:
{
  "best_deal_store": "Amazon India",
  "best_deal_price": "₹89,990",
  "savings_vs_highest": "₹5,000",
  "recommendation": "Buy from Amazon India for the best deal with HDFC 10% off.",
  "voice_summary": "The best price is on Amazon at ₹89,990. With HDFC card you save another ₹1,500."
}
"""

async def find_best_purchase_option(product_name: str, product_price: float = None) -> dict:
    """
    Finds prices across all major Indian e-commerce stores.
    Returns sorted list + best deal recommendation.
    """
    store_prices = await get_prices_across_stores(product_name, product_price)

    if not store_prices:
        return {
            "stores": [],
            "recommendation": "Could not fetch live prices. Search manually.",
            "voice_summary": "I couldn't fetch live prices right now. Try checking Amazon or Flipkart directly.",
            "best_deal_store": "Amazon India",
        }

    prompt = f"""
Product: {product_name}
Store prices found:
{json.dumps(store_prices, indent=2)}

Generate the purchase recommendation JSON.
"""

    try:
        model = get_purchase_model()
        response = await asyncio.wait_for(
            model.generate_content_async(prompt, request_options={"timeout": 15.0}),
            timeout=20.0,
        )
        raw = response.text.strip()
    except Exception as e:
        print(f"[PurchaseAgent] Gemini recommendation failed: {e}")
        return {
            "stores": store_prices,
            "best_deal_store": store_prices[0]["store"] if store_prices else "Unknown",
            "recommendation": "Check the listed stores for the best price.",
            "voice_summary": "Here are the current prices across stores."
        }

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        result = json.loads(raw)
        result["stores"] = store_prices
        return result
    except:
        return {
            "stores": store_prices,
            "best_deal_store": store_prices[0]["store"] if store_prices else "Unknown",
            "recommendation": "Check the listed stores for the best price.",
            "voice_summary": "Here are the current prices across stores."
        }
