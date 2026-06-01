import os
import asyncio
try:
    import asyncpg
except ImportError:
    asyncpg = None
import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from tools.price_scraper import get_prices_across_stores, STORE_NAMES

load_dotenv()

DB_URL = os.getenv("DATABASE_URL")

# CSS Selectors for common e-commerce stores
SELECTORS = {
    "amazon.in": [
        "span.a-price-whole",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        "span.a-offscreen"
    ],
    "flipkart.com": [
        "div._30jeq3._16Jk6d",
        "div.Nx95iH",
        "div._30jeq3"
    ],
    "croma.com": [
        "span#pdp-product-price",
        ".outer-price-container .amount"
    ],
    "reliancedigital.in": [
        "span.pdp__priceSection__price"
    ]
}

def clean_price_string(price_str: str) -> float:
    """Extract numeric price value from text."""
    try:
        # Strip currency symbols and commas
        cleaned = "".join(c for c in price_str if c.isdigit() or c == '.')
        return float(cleaned)
    except Exception:
        return 0.0

async def scrape_url_price(url: str, domain: str) -> float:
    """Uses Playwright to fetch the page and BeautifulSoup to parse the price."""
    # Import Playwright dynamically since it is a heavy dependency
    from playwright.async_api import async_playwright

    if domain not in SELECTORS:
        return 0.0

    print(f"[Scraper] Scraping direct URL: {url} on {domain}...")
    try:
        async with async_playwright() as p:
            # Launch browser in headless mode
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()
            
            # Wait up to 15 seconds to load
            await page.goto(url, timeout=15000, wait_until="domcontentloaded")
            
            # Allow some extra time for dynamic JS components to render
            await asyncio.sleep(2.0)
            
            content = await page.content()
            await browser.close()

            # Parse with BeautifulSoup
            soup = BeautifulSoup(content, "html.parser")
            for selector in SELECTORS[domain]:
                element = soup.select_one(selector)
                if element:
                    price_text = element.get_text().strip()
                    price_val = clean_price_string(price_text)
                    if price_val > 100:  # Plausible price
                        print(f"[Scraper] Found price {price_val} using selector '{selector}'")
                        return price_val

            print(f"[Scraper] No price found in selector match for {domain}")
            return 0.0
    except Exception as e:
        print(f"[Scraper] Direct scrape failed for {url}: {e}")
        return 0.0

async def run_nightly_price_scraper():
    """
    Nightly cron job.
    1. Reads all products from DB.
    2. Checks if we already have direct store links in price_history.
    3. Scrapes those links directly using Playwright (saves SerpApi credits).
    4. If no links exist or scraping fails, falls back to SerpApi search.
    5. Saves results to price_history and updates products.CheapestPrice.
    """
    print("Starting Nightly Price Scraper Job...")
    if not asyncpg:
        print("[Scraper] asyncpg is not installed. Cannot run nightly price scraper.")
        return
    conn = await asyncpg.connect(DB_URL)
    try:
        # Get all active products
        products = await conn.fetch("SELECT id, name, category FROM products")
        if not products:
            print("[Scraper] No products in database to update.")
            return

        for prod in products:
            product_id = prod["id"]
            product_name = prod["name"]
            
            print(f"\n[Scraper] Processing: {product_name}...")
            
            # Try to get existing links for this product from price history
            stored_links = await conn.fetch("""
                SELECT DISTINCT ON (store) store, price, recorded_at
                FROM price_history
                WHERE product_id = $1
                ORDER BY store, recorded_at DESC
            """, product_id)
            
            scraped_prices = []
            
            # If we have history, try to scrape directly
            for link_row in stored_links:
                store_domain = None
                for dom, name in STORE_NAMES.items():
                    if name.lower() in link_row["store"].lower():
                        store_domain = dom
                        break
                
                # Check if we can find a direct url stored in DB
                # Note: Currently we might store the dynamic redirects or real URLs.
                # If we have a URL, we try to direct scrape.
                # For this setup, we'll run the direct scraper if we have a real e-commerce link.
                url = link_row.get("link") # If we expand schema to store links
                
                # If no URL is saved explicitly, we fall back to SerpApi
                if not url or "#" in url:
                    continue
                
                scraped_val = await scrape_url_price(url, store_domain)
                if scraped_val > 0:
                    scraped_prices.append({
                        "store": link_row["store"],
                        "price": scraped_val,
                        "link": url
                    })

            # If direct scraping didn't yield all stores, fall back to SerpApi search
            if len(scraped_prices) < len(STORE_NAMES):
                print(f"[Scraper] Falling back to SerpApi search for {product_name}...")
                serp_results = await get_prices_across_stores(product_name)
                
                for res in serp_results:
                    # Save to price_history
                    await conn.execute("""
                        INSERT INTO price_history (product_id, product_name, store, price)
                        VALUES ($1, $2, $3, $4)
                    """, product_id, product_name, res["store"], res["price_numeric"])
                    
                    scraped_prices.append({
                        "store": res["store"],
                        "price": res["price_numeric"],
                        "link": res["link"]
                    })
            else:
                # Save the direct scraped values to price history
                for sp in scraped_prices:
                    await conn.execute("""
                        INSERT INTO price_history (product_id, product_name, store, price)
                        VALUES ($1, $2, $3, $4)
                    """, product_id, product_name, sp["store"], sp["price"])

            # Find cheapest price
            if scraped_prices:
                cheapest = min(scraped_prices, key=lambda x: x["price"])
                print(f"[Scraper] Cheapest store for {product_name} is {cheapest['store']} at ₹{cheapest['price']}")
                
                # Update main products table with cheapest price
                await conn.execute("""
                    UPDATE products 
                    SET price = $1, updated_at = NOW()
                    WHERE id = $2
                """, cheapest["price"], product_id)

        print("\nNightly Price Scraper Job Completed Successfully!")

    except Exception as e:
        print(f"[Scraper] Job failed with error: {e}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(run_nightly_price_scraper())
