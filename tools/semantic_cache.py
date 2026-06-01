import os
import json
import asyncio
try:
    import asyncpg
except ImportError:
    asyncpg = None
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Configure Gemini for embedding
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=api_key)

class SemanticCache:
    def __init__(self, db_url: str = None):
        self.db_url = db_url or os.getenv("DATABASE_URL")
        self.model_name = "models/text-embedding-004"
        self.enabled = os.getenv("ENABLE_SEMANTIC_CACHE", "false").lower() == "true"

    async def get_embedding(self, text: str) -> list[float]:
        """Fetch vector embedding for the query."""
        response = await asyncio.wait_for(
            asyncio.to_thread(
                genai.embed_content,
                model=self.model_name,
                content=text,
                task_type="RETRIEVAL_DOCUMENT",
            ),
            timeout=3.0,
        )
        return response["embedding"]

    async def get_cached_response(self, query: str) -> dict | None:
        """
        Query the PostgreSQL semantic cache.
        If cosine similarity is > 0.92, returns the cached response dictionary.
        """
        clean_query = query.strip().lower()
        if not self.enabled or not asyncpg or not self.db_url:
            return None
        conn = await asyncpg.connect(self.db_url, timeout=2.0)
        try:
            # First, check if pgvector extension and semantic_cache table exist
            table_check = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'semantic_cache'
                );
            """)
            if not table_check:
                return None

            # Get embedding
            embedding = await self.get_embedding(clean_query)
            emb_str = "[" + ",".join(map(str, embedding)) + "]"

            # Query pgvector for cosine similarity
            # Cosine similarity = 1 - cosine_distance (<=>)
            row = await conn.fetchrow(f"""
                SELECT response_json, 
                       (1 - (query_embedding <=> '{emb_str}'::vector)) as similarity
                FROM semantic_cache
                ORDER BY query_embedding <=> '{emb_str}'::vector
                LIMIT 1
            """)

            if row:
                similarity = float(row["similarity"])
                print(f"[SemanticCache] Closest match similarity: {similarity:.4f}")
                if similarity > 0.92:
                    print(f"[SemanticCache] HIT! Returning cached response for query: '{query}'")
                    return json.loads(row["response_json"])
            
            print(f"[SemanticCache] MISS for query: '{query}'")
            return None

        except Exception as e:
            print(f"[SemanticCache] Error reading cache: {e}")
            return None
        finally:
            await conn.close()

    async def save_to_cache(self, query: str, response: dict):
        """Saves a query and its response to the PostgreSQL cache."""
        clean_query = query.strip().lower()
        if not self.enabled or not asyncpg or not self.db_url:
            return
        conn = await asyncpg.connect(self.db_url, timeout=2.0)
        try:
            # Verify table exists
            table_check = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'semantic_cache'
                );
            """)
            if not table_check:
                return

            embedding = await self.get_embedding(clean_query)
            emb_str = "[" + ",".join(map(str, embedding)) + "]"
            resp_str = json.dumps(response)

            await conn.execute(f"""
                INSERT INTO semantic_cache (query, query_embedding, response_json, created_at)
                VALUES ($1, '{emb_str}'::vector, $2, NOW())
                ON CONFLICT (query) DO UPDATE 
                SET query_embedding = '{emb_str}'::vector, response_json = $2, created_at = NOW()
            """, clean_query, resp_str)
            print(f"[SemanticCache] Successfully cached response for query: '{query}'")
        except Exception as e:
            print(f"[SemanticCache] Error saving to cache: {e}")
        finally:
            await conn.close()
