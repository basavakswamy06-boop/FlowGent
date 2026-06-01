import os
import json
import asyncio
try:
    import asyncpg
except ImportError:
    asyncpg = None
import redis.asyncio as aioredis
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL")

# Global pool references
_pg_pool = None
_redis_client = None
_use_fallback_db = False
_fallback_db_data = {
    "products": {},
    "interactions": [],
    "price_alerts": [],
    "price_history": [],
    "semantic_cache": {},
    "user_profiles": {},
    "comparisons": {},
    "user_interactions": [],
    "games": {},
    "user_gaming_profiles": {},
    "game_interactions": [],
    "game_platform_prices": {}
}

# Redis Mock Fallback
class MockRedis:
    def __init__(self):
        self.store = {}
    async def get(self, key):
        return self.store.get(key)
    async def set(self, key, value, ex=None):
        self.store[key] = value
        return True
    async def delete(self, key):
        self.store.pop(key, None)
        return True
    async def ping(self):
        return True

async def init_services():
    """Initializes Postgres and Redis connection pools with graceful fallbacks."""
    global _pg_pool, _redis_client, _use_fallback_db
    
    # 1. Initialize Postgres
    if DB_URL and asyncpg:
        try:
            _pg_pool = await asyncpg.create_pool(DB_URL, min_size=1, max_size=10, timeout=5.0)
            print("[DBHelper] Connected to PostgreSQL pool.")
            # Enable pgvector if possible
            async with _pg_pool.acquire() as conn:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        except Exception as e:
            print(f"[DBHelper] PostgreSQL connection failed: {e}. Falling back to in-memory SQLite emulator.")
            _use_fallback_db = True
    else:
        if not asyncpg:
            print("[DBHelper] asyncpg is not installed. Falling back to in-memory SQLite emulator.")
        _use_fallback_db = True

    # 2. Initialize Redis
    if REDIS_URL:
        try:
            client = aioredis.from_url(REDIS_URL, socket_timeout=2.0)
            await client.ping()
            _redis_client = client
            print("[DBHelper] Connected to Redis.")
        except Exception as e:
            print(f"[DBHelper] Redis connection failed: {e}. Falling back to in-memory Redis simulator.")
            _redis_client = MockRedis()
    else:
        _redis_client = MockRedis()

async def get_pg_conn():
    global _pg_pool
    if _use_fallback_db or not _pg_pool:
        return None
    try:
        return await _pg_pool.acquire()
    except Exception:
        return None

async def release_pg_conn(conn):
    global _pg_pool
    if conn and _pg_pool:
        await _pg_pool.release(conn)

async def get_redis():
    global _redis_client
    if not _redis_client:
        await init_services()
    return _redis_client

# ── POSTGRESQL OPERATIONS WITH FALLBACKS ──────────────────────────────────────

async def save_product_to_db(product: dict):
    """Saves a product details and aspect scores into the database."""
    pid = product.get("id")
    if not pid:
        return

    # Extract price numeric
    price = product.get("price_numeric")
    if not price:
        price_str = str(product.get("price", "0"))
        try:
            price = float("".join(c for c in price_str if c.isdigit() or c == "."))
        except:
            price = 0.0

    conn = await get_pg_conn()
    if conn:
        try:
            # Check if embedding already exists to avoid calling Gemini API again
            exists = await conn.fetchval("SELECT EXISTS(SELECT 1 FROM products WHERE id = $1)", pid)
            
            # Generate aspect sentiment scores if not present
            specs = product.get("specs", {})
            if "sentiment_radar" not in specs:
                from tools.sentiment_analyser import SentimentAnalyser
                analyser = SentimentAnalyser()
                sentiment = await analyser.analyze_reviews(product["name"], [])
                specs["sentiment_radar"] = sentiment
                product["specs"] = specs

            embedding_vector_str = None
            if not exists:
                # Generate text embedding using models/text-embedding-004
                try:
                    from tools.recommendation_engine import RecommendationEngine
                    rec = RecommendationEngine()
                    spec_text = f"{product['name']} {product.get('brand','')} {product.get('category','')} {json.dumps(specs)}"
                    emb = await rec.get_embedding(spec_text)
                    embedding_vector_str = "[" + ",".join(map(str, emb)) + "]"
                except Exception as e:
                    print(f"[DBHelper] Error generating embedding: {e}")

            if exists:
                await conn.execute("""
                    UPDATE products 
                    SET price = $1, rating = $2, reviews = $3, specs = $4, updated_at = NOW()
                    WHERE id = $5
                """, price, product.get("rating"), product.get("reviews", 0), json.dumps(specs), pid)
            else:
                if embedding_vector_str:
                    await conn.execute(f"""
                        INSERT INTO products (id, name, brand, category, price, rating, reviews, image_url, specs, spec_embedding, updated_at)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, '{embedding_vector_str}'::vector, NOW())
                    """, pid, product["name"], product.get("brand"), product.get("category"), price, product.get("rating"), product.get("reviews", 0), product.get("image_url") or product.get("image"), json.dumps(specs))
                else:
                    await conn.execute("""
                        INSERT INTO products (id, name, brand, category, price, rating, reviews, image_url, specs, updated_at)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW())
                    """, pid, product["name"], product.get("brand"), product.get("category"), price, product.get("rating"), product.get("reviews", 0), product.get("image_url") or product.get("image"), json.dumps(specs))

            # Record in price history
            cheapest_store = "Google Shopping"
            if product.get("purchase_options"):
                cheapest_store = product["purchase_options"][0].get("store", cheapest_store)
            elif product.get("store"):
                cheapest_store = product["store"]
                
            await conn.execute("""
                INSERT INTO price_history (product_id, product_name, store, price, recorded_at)
                VALUES ($1, $2, $3, $4, NOW())
            """, pid, product["name"], cheapest_store, price)

        except Exception as e:
            print(f"[DBHelper] Postgres save_product error: {e}")
        finally:
            await release_pg_conn(conn)
    else:
        # Fallback local save
        _fallback_db_data["products"][pid] = product
        _fallback_db_data["price_history"].append({
            "product_id": pid,
            "product_name": product["name"],
            "store": product.get("store", "Fallback Store"),
            "price": price,
            "recorded_at": "now"
        })

async def record_interaction(user_id: str, product_id: str, interaction_type: str, dwell_time: int = 0):
    """Records user action for collaborative recommendations and LightGBM ranking."""
    conn = await get_pg_conn()
    if conn:
        try:
            await conn.execute("""
                INSERT INTO interactions (user_id, product_id, interaction_type, dwell_time, created_at)
                VALUES ($1, $2, $3, $4, NOW())
            """, user_id, product_id, interaction_type, dwell_time)
            print(f"[DBHelper] Interaction recorded: user={user_id}, prod={product_id}, type={interaction_type}")
        except Exception as e:
            print(f"[DBHelper] Postgres record_interaction error: {e}")
        finally:
            await release_pg_conn(conn)
    else:
        _fallback_db_data["interactions"].append({
            "user_id": user_id,
            "product_id": product_id,
            "interaction_type": interaction_type,
            "dwell_time": dwell_time
        })

async def get_price_history(product_id: str) -> list[dict]:
    """Retrieves weekly price history to build Sparkline/Radar Chart details."""
    conn = await get_pg_conn()
    if conn:
        try:
            rows = await conn.fetch("""
                SELECT store, price, recorded_at 
                FROM price_history
                WHERE product_id = $1
                ORDER BY recorded_at ASC
            """, product_id)
            return [dict(r) for r in rows]
        except Exception as e:
            print(f"[DBHelper] Postgres get_price_history error: {e}")
            return []
        finally:
            await release_pg_conn(conn)
    else:
        # Fallback filter
        return [
            h for h in _fallback_db_data["price_history"]
            if h["product_id"] == product_id
        ]

async def create_price_alert(user_id: str, product_id: str, product_name: str, target_price: float, email: str, whatsapp: str, channel: str):
    """Subscribes user to a price alert drop."""
    conn = await get_pg_conn()
    if conn:
        try:
            alert_id = await conn.fetchval("""
                INSERT INTO price_alerts (user_id, product_id, product_name, target_price, notify_email, notify_whatsapp, channel, is_active, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE, NOW())
                RETURNING id
            """, user_id, product_id, product_name, target_price, email, whatsapp, channel)
            return str(alert_id)
        except Exception as e:
            print(f"[DBHelper] Postgres create_price_alert error: {e}")
            return None
        finally:
            await release_pg_conn(conn)
    else:
        alert = {
            "id": f"fallback_alert_{len(_fallback_db_data['price_alerts'])}",
            "user_id": user_id,
            "product_id": product_id,
            "product_name": product_name,
            "target_price": target_price,
            "notify_email": email,
            "notify_whatsapp": whatsapp,
            "channel": channel,
            "is_active": True
        }
        _fallback_db_data["price_alerts"].append(alert)
        return alert["id"]

# ── COMPARISONS & DETAILED USER INTERACTIONS ─────────────────────────────────

async def save_comparison_to_db(slug: str, title: str, p1_id: str, p2_id: str, data: dict) -> bool:
    """Saves a compared products pair and visual comparison matrix by slug."""
    conn = await get_pg_conn()
    if conn:
        try:
            await conn.execute("""
                INSERT INTO comparisons (slug, title, product_1_id, product_2_id, comparison_data, created_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                ON CONFLICT (slug) DO UPDATE
                SET title = $2, comparison_data = $5
            """, slug, title, p1_id, p2_id, json.dumps(data))
            return True
        except Exception as e:
            print(f"[DBHelper] Postgres save_comparison error: {e}")
            return False
        finally:
            await release_pg_conn(conn)
    else:
        _fallback_db_data["comparisons"][slug] = {
            "slug": slug,
            "title": title,
            "product_1_id": p1_id,
            "product_2_id": p2_id,
            "comparison_data": data,
            "created_at": "now"
        }
        return True

async def get_comparison_by_slug(slug: str) -> dict:
    """Retrieves saved comparison details by slug."""
    conn = await get_pg_conn()
    if conn:
        try:
            row = await conn.fetchrow("""
                SELECT slug, title, product_1_id, product_2_id, comparison_data 
                FROM comparisons
                WHERE slug = $1
            """, slug)
            if row:
                res = dict(row)
                res["comparison_data"] = json.loads(res["comparison_data"])
                return res
            return None
        except Exception as e:
            print(f"[DBHelper] Postgres get_comparison error: {e}")
            return None
        finally:
            await release_pg_conn(conn)
    else:
        return _fallback_db_data["comparisons"].get(slug)

async def log_user_interaction(user_id: str, product_id: str, interaction_type: str, dwell_time: int = 0) -> bool:
    """Logs detailed user interaction event (card_view, swap, buy_click) in the user_interactions table."""
    conn = await get_pg_conn()
    if conn:
        try:
            await conn.execute("""
                INSERT INTO user_interactions (user_id, product_id, interaction_type, dwell_time, created_at)
                VALUES ($1, $2, $3, $4, NOW())
            """, user_id, product_id, interaction_type, dwell_time)
            print(f"[DBHelper] Detailed User Interaction: {user_id} -> {product_id} ({interaction_type})")
            return True
        except Exception as e:
            print(f"[DBHelper] Postgres log_user_interaction error: {e}")
            return False
        finally:
            await release_pg_conn(conn)
    else:
        _fallback_db_data["user_interactions"].append({
            "user_id": user_id,
            "product_id": product_id,
            "interaction_type": interaction_type,
            "dwell_time": dwell_time,
            "created_at": "now"
        })
        return True
