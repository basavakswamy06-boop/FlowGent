import httpx
import os
from typing import Optional
from tools.curated_catalog import get_catalog_for_query

async def search_products(query: str, category: str = "", budget_inr: Optional[int] = None) -> list[dict]:
    """
    Search for products matching query.
    1. Try SerpApi if available.
    2. Fallback to premium mock products if SerpApi fails or is missing.
    """
    search_query = f"{category} {query}".lower().strip()
    api_key = os.getenv("SERPAPI_KEY")

    live_search_enabled = os.getenv("ENABLE_LIVE_SEARCH", "false").lower() == "true"
    if api_key and live_search_enabled:
        try:
            print("Using SerpApi for professional real-time Google Shopping data...")
            # Build a precise INR-focused query
            clean_q = f"{category} {query}".strip()
            tech_keywords = [
                "laptop", "phone", "tv", "audio", "camera", "headphone", "watch", "speaker",
                "monitor", "ssd", "ram", "cpu", "gpu", "rtx", "intel", "amd", "apple", "samsung",
                "sony", "bose", "hp", "asus", "lenovo", "dell", "tablet", "ipad", "galaxy", "device",
                "gadget", "earbud", "console", "playstation", "xbox", "nintendo", "oneplus", "redmi",
                "realme", "poco", "vivo", "oppo", "pixel", "iphone", "motorola"
            ]
            if not any(k in clean_q.lower() for k in tech_keywords):
                clean_q += " electronics"

            params = {
                "engine": "google_shopping",
                "q": clean_q + (f" under {budget_inr} INR" if budget_inr else " India price"),
                "api_key": api_key,
                "num": 12,
                "gl": "in",
                "hl": "en",
                "currency": "INR"
            }
            async with httpx.AsyncClient(timeout=6.0) as client:
                response = await client.get("https://serpapi.com/search", params=params)
                data = response.json()
                shopping_results = data.get("shopping_results", [])

                if shopping_results:
                    results = []
                    blacklist = ["bag", "perfume", "cologne", "scent", "shirt", "shoes", "pants", "tea",
                                  "coffee", "chocolate", "mug", "pillow", "bed", "sofa", "table", "chair",
                                  "toy", "shampoo", "oil", "soap", "jacket", "coat", "boots", "tshirt",
                                  "jeans", "wallet", "belt", "book", "pen", "diary", "sticker", "poster"]
                    for item in shopping_results[:12]:
                        title = item.get("title", "Unknown")
                        # Filter out non-electronic items
                        if any(b in title.lower() for b in blacklist):
                            continue
                        price_raw = item.get("price", "0")
                        price_num = extract_price(price_raw)
                        # Filter out suspiciously low prices for electronics (likely accessories not products)
                        if price_num > 0 and price_num < 500:
                            continue
                        results.append({
                            "name": title,
                            "price": price_raw if price_raw else f"₹{price_num:,.0f}",
                            "price_numeric": price_num,
                            "source": item.get("source", ""),
                            "link": item.get("link", "#"),
                            "image": item.get("thumbnail", ""),
                            "rating": item.get("rating", 0),
                            "reviews": item.get("reviews", 0),
                        })
                        if len(results) >= 6:
                            break
                    if results:
                        return results
        except Exception as e:
            print(f"SerpApi search failed, falling back to mock: {e}")

    # Premium High-Definition Mock Fallbacks
    print("Using high-definition fallback product results...")
    _, curated_products = get_catalog_for_query(search_query, budget_inr)
    return curated_products
    
    # 1. Gaming Laptops
    if "laptop" in search_query or "computer" in search_query:
        return [
            {
                "name": "HP Omen 16 (Ryzen 7, RTX 4060, 16GB, 1TB SSD)",
                "price": "₹1,14,990",
                "price_numeric": 114990,
                "source": "HP Store",
                "link": "https://www.hp.com",
                "image": "https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=500&auto=format&fit=crop&q=80",
                "rating": 4.6,
                "reviews": 342,
            },
            {
                "name": "ASUS TUF Gaming A15 (Ryzen 5, RTX 4050, 16GB, 512GB SSD)",
                "price": "₹84,990",
                "price_numeric": 84990,
                "source": "ASUS Store",
                "link": "https://www.asus.com",
                "image": "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?w=500&auto=format&fit=crop&q=80",
                "rating": 4.4,
                "reviews": 824,
            },
            {
                "name": "Lenovo Legion Slim 5 (Ryzen 7, RTX 4060, 16GB, 1TB SSD)",
                "price": "₹1,24,990",
                "price_numeric": 124990,
                "source": "Lenovo Store",
                "link": "https://www.lenovo.com",
                "image": "https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=500&auto=format&fit=crop&q=80",
                "rating": 4.7,
                "reviews": 156,
            }
        ]
        
    # 2. Smartphones
    elif "phone" in search_query or "mobile" in search_query or "iphone" in search_query or "galaxy" in search_query:
        return [
            {
                "name": "Apple iPhone 15 Pro (128GB, Natural Titanium)",
                "price": "₹1,29,900",
                "price_numeric": 129900,
                "source": "Apple Store",
                "link": "https://www.apple.com",
                "image": "https://images.unsplash.com/photo-1510557880182-3d4d3cba35a5?w=500&auto=format&fit=crop&q=80",
                "rating": 4.8,
                "reviews": 1420,
            },
            {
                "name": "Samsung Galaxy S24 Ultra (256GB, Titanium Black)",
                "price": "₹1,24,999",
                "price_numeric": 124999,
                "source": "Samsung Store",
                "link": "https://www.samsung.com",
                "image": "https://images.unsplash.com/photo-1610945265064-0e34e5519bbf?w=500&auto=format&fit=crop&q=80",
                "rating": 4.7,
                "reviews": 954,
            }
        ]
        
    # 3. Headphones / Audio
    elif "headphone" in search_query or "earbud" in search_query or "audio" in search_query or "sound" in search_query:
        return [
            {
                "name": "Sony WH-1000XM5 Wireless ANC Headphones",
                "price": "₹29,990",
                "price_numeric": 29900,
                "source": "Sony India",
                "link": "https://www.sony.co.in",
                "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=500&auto=format&fit=crop&q=80",
                "rating": 4.7,
                "reviews": 2150,
            },
            {
                "name": "Bose QuietComfort Ultra Wireless Headphones",
                "price": "₹35,900",
                "price_numeric": 35900,
                "source": "Bose India",
                "link": "https://www.boseindia.com",
                "image": "https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=500&auto=format&fit=crop&q=80",
                "rating": 4.6,
                "reviews": 680,
            }
        ]
        
    # 4. Smart TV
    elif "tv" in search_query or "television" in search_query or "screen" in search_query:
        return [
            {
                "name": "LG C3 55-inch 4K Smart OLED TV",
                "price": "₹1,39,990",
                "price_numeric": 139990,
                "source": "LG India",
                "link": "https://www.lg.com",
                "image": "https://images.unsplash.com/photo-1593305841991-05c297ba4575?w=500&auto=format&fit=crop&q=80",
                "rating": 4.8,
                "reviews": 412,
            },
            {
                "name": "Samsung Neo QLED 4K QN90C 55-inch TV",
                "price": "₹1,19,900",
                "price_numeric": 119900,
                "source": "Samsung India",
                "link": "https://www.samsung.com",
                "image": "https://images.unsplash.com/photo-1593784991095-a205069470b6?w=500&auto=format&fit=crop&q=80",
                "rating": 4.7,
                "reviews": 289,
            }
        ]
        
    # Generic Fallback
    return [
        {
            "name": "Apple iPad Pro 11-inch (M4 Chip, Wi-Fi, 256GB)",
            "price": "₹99,900",
            "price_numeric": 99900,
            "source": "Apple Store",
            "link": "https://www.apple.com",
            "image": "https://images.unsplash.com/photo-1544244015-0df4b3ffc6b0?w=500&auto=format&fit=crop&q=80",
            "rating": 4.8,
            "reviews": 112,
        },
        {
            "name": "Samsung Galaxy Tab S9 Ultra (Wi-Fi, 256GB)",
            "price": "₹1,08,999",
            "price_numeric": 108999,
            "source": "Samsung Store",
            "link": "https://www.samsung.com",
            "image": "https://images.unsplash.com/photo-1589739900243-4b52cd9b104e?w=500&auto=format&fit=crop&q=80",
            "rating": 4.7,
            "reviews": 84,
        }
    ]

def extract_price(price_str: str) -> float:
    """Extract numeric value from price string like '₹89,990'"""
    try:
        cleaned = price_str.replace("₹", "").replace(",", "").replace("$", "").strip()
        return float(cleaned.split()[0])
    except:
        return 0.0
