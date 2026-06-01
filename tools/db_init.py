import asyncio
import os
try:
    import asyncpg
except ImportError:
    asyncpg = None
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL")

async def init_db():
    if not asyncpg:
        print("[DBInit] asyncpg is not installed. Cannot initialize database.")
        return
    print(f"Connecting to database at {DB_URL}...")
    conn = await asyncpg.connect(DB_URL)
    try:
        # 1. Enable pgvector extension
        print("Enabling pgvector extension...")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

        # 2. Create tables
        print("Creating tables...")
        
        # User Preference Profiles
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id TEXT PRIMARY KEY,
                preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        # Price Alerts
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS price_alerts (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                target_price NUMERIC(10,2) NOT NULL,
                notify_email TEXT,
                notify_whatsapp TEXT,
                channel TEXT DEFAULT 'both',
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        # Price History
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS price_history (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                store TEXT NOT NULL,
                price NUMERIC(10,2) NOT NULL,
                recorded_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_price_history_prod_date ON price_history (product_id, recorded_at DESC);")

        # Products with pgvector embedding (768 dimensions for models/text-embedding-004)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                brand TEXT,
                category TEXT,
                price NUMERIC(10,2),
                rating NUMERIC(3,2),
                reviews INTEGER DEFAULT 0,
                image_url TEXT,
                specs JSONB DEFAULT '{}'::jsonb,
                spec_embedding vector(768),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        # Interactions matrix for collaborative filtering and LightGBM ranking
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS interactions (
                id SERIAL PRIMARY KEY,
                user_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                interaction_type TEXT NOT NULL, -- 'click', 'hover', 'swap', 'buy'
                dwell_time INTEGER DEFAULT 0,  -- in seconds
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        # Semantic query cache with vector(768)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS semantic_cache (
                id SERIAL PRIMARY KEY,
                query TEXT NOT NULL UNIQUE,
                query_embedding vector(768) NOT NULL,
                response_json JSONB NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)

        # Shareable Comparisons
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS comparisons (
                id SERIAL PRIMARY KEY,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                product_1_id TEXT NOT NULL,
                product_2_id TEXT NOT NULL,
                comparison_data JSONB NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_comparisons_slug ON comparisons (slug);")

        # Detailed User Interactions
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_interactions (
                id SERIAL PRIMARY KEY,
                user_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                interaction_type TEXT NOT NULL, -- 'card_view', 'swap', 'buy_click'
                dwell_time INTEGER DEFAULT 0,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_user_interactions_uid ON user_interactions (user_id);")
        
        # --- Gaming Tables (Agent 6) ---
        print("Creating gaming agent tables...")
        
        # Games Catalog Table
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS games (
                id              TEXT PRIMARY KEY,
                title           TEXT NOT NULL,
                platforms       TEXT[],
                genres          TEXT[],
                metacritic      INTEGER,
                avg_playtime_hrs FLOAT,
                price_inr       NUMERIC(10,2),
                is_free         BOOLEAN DEFAULT FALSE,
                multiplayer     BOOLEAN DEFAULT FALSE,
                release_date    DATE,
                cover_image     TEXT,
                description     TEXT,
                embedding       vector(768),
                updated_at      TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        
        # Gaming Indexes
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_games_embedding ON games USING hnsw (embedding vector_cosine_ops);")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_games_platforms ON games USING GIN (platforms);")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_games_genres ON games USING GIN (genres);")
        
        # User Gaming Profiles
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_gaming_profiles (
                user_id             TEXT PRIMARY KEY,
                genre_affinity      JSONB DEFAULT '{}'::jsonb,
                platform_primary    TEXT,
                avg_session_hrs     FLOAT DEFAULT 0,
                completion_rate     FLOAT DEFAULT 0,
                achievement_hunter  FLOAT DEFAULT 0,
                multiplayer_pref    FLOAT DEFAULT 0,
                price_ceiling_inr   NUMERIC(10,2) DEFAULT 2000,
                play_pattern        JSONB DEFAULT '{}'::jsonb,
                total_sessions      INTEGER DEFAULT 0,
                updated_at          TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        
        # Game Interactions
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_interactions (
                id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id         TEXT NOT NULL,
                game_id         TEXT NOT NULL,
                session_id      TEXT NOT NULL,
                event_type      TEXT NOT NULL,
                dwell_ms        INTEGER,
                rating          SMALLINT,
                play_hrs        FLOAT,
                created_at      TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_game_interactions_uid ON game_interactions (user_id, created_at DESC);")
        
        # Game Platform Prices
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_platform_prices (
                game_id     TEXT NOT NULL,
                platform    TEXT NOT NULL,
                price_inr   NUMERIC(10,2),
                is_on_sale  BOOLEAN DEFAULT FALSE,
                sale_ends   DATE,
                store_url   TEXT,
                PRIMARY KEY (game_id, platform)
            );
        """)
        
        print("Database schema successfully initialized!")
    except Exception as e:
        print(f"Error initializing database: {e}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(init_db())
