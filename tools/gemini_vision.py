import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Configure Gemini
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=api_key)

class GeminiVisionExtractor:
    def __init__(self):
        self.model_name = "gemini-2.5-flash"
        self.model = genai.GenerativeModel(self.model_name)

    async def extract_product(self, image_bytes: bytes, mime_type: str) -> dict:
        """
        Uses Gemini Vision (gemini-2.5-flash) to extract product specs and names from an uploaded image.
        Returns a dictionary with product details and a clean search query.
        """
        prompt = """
You are a shopping expert assistant, similar to Google Lens but specializing in technical specs.
Analyze the uploaded image (which could be a spec sheet, product box, laptop sticker, or the device itself).
Identify the product and extract:
1. Brand
2. Model / Product Name
3. Category (e.g., Laptops, Smartphones, Tablets, Smartwatches, TVs)
4. Technical Specifications (CPU, GPU, RAM, Storage, Display Size, etc. as appropriate)
5. A search query that can be used on Google Shopping to find this exact product and its prices.

Respond ONLY with a JSON object containing these keys:
{
  "brand": "Brand Name",
  "product_name": "Detailed Model Name",
  "category": "Laptops",
  "specs": {
    "cpu": "Intel Core i7 13th Gen",
    "ram": "16GB DDR5",
    "gpu": "RTX 4060",
    "storage": "512GB SSD",
    "display": "15.6 inch FHD 144Hz"
  },
  "search_query": "brand model specs to search"
}
"""
        # Format image for Gemini API upload
        image_part = {
            "mime_type": mime_type,
            "data": image_bytes
        }

        try:
            response = await self.model.generate_content_async([prompt, image_part])
            raw = response.text.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()
            return json.loads(raw)
        except Exception as e:
            print(f"[GeminiVision] Error extracting product: {e}")
            return {
                "brand": "Unknown",
                "product_name": "Scanned Product",
                "category": "Unknown",
                "specs": {},
                "search_query": "laptop"
            }
