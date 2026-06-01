import asyncio
import os
from datetime import datetime, timezone

import google.generativeai as genai
import httpx
from dotenv import load_dotenv

try:
    import asyncpg
except ImportError:
    asyncpg = None

load_dotenv()

IGDB_CLIENT_ID = os.getenv("IGDB_CLIENT_ID")
IGDB_CLIENT_SECRET = os.getenv("IGDB_CLIENT_SECRET")
DB_URL = os.getenv("DATABASE_URL")

PLATFORM_MAP = {
    "49": "xbox_360",
    "80": "xbox_one",
    "169": "xbox_x",
    "48": "ps4",
    "167": "ps5",
    "6": "pc",
    "34": "android",
    "39": "ios",
}


async def get_igdb_token() -> str:
    if not IGDB_CLIENT_ID or not IGDB_CLIENT_SECRET:
        raise RuntimeError("IGDB_CLIENT_ID and IGDB_CLIENT_SECRET must be configured")

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            "https://id.twitch.tv/oauth2/token",
            params={
                "client_id": IGDB_CLIENT_ID,
                "client_secret": IGDB_CLIENT_SECRET,
                "grant_type": "client_credentials",
            },
        )
        response.raise_for_status()
        return response.json()["access_token"]


def _cover_url(game: dict) -> str:
    url = game.get("cover", {}).get("url") or ""
    if url.startswith("//"):
        return f"https:{url.replace('t_thumb', 't_cover_big')}"
    return url


def _release_date(first_release_date: int | None):
    if not first_release_date:
        return None
    return datetime.fromtimestamp(first_release_date, tz=timezone.utc).date()


def _embedding_for(game: dict, genres: list[str]) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None

    genai.configure(api_key=api_key)
    embed_text = f"{game.get('name', '')} {' '.join(genres)} {game.get('summary', '')[:500]}"
    result = genai.embed_content(
        model="models/text-embedding-004",
        content=embed_text,
        task_type="RETRIEVAL_DOCUMENT",
    )
    return "[" + ",".join(map(str, result["embedding"])) + "]"


async def sync_games_to_db(limit: int = 500) -> dict:
    """Fetch top-rated games from IGDB and upsert them into the pgvector catalog."""
    if not asyncpg:
        raise RuntimeError("asyncpg is not installed")
    if not DB_URL:
        raise RuntimeError("DATABASE_URL must be configured")

    token = await get_igdb_token()
    headers = {
        "Client-ID": IGDB_CLIENT_ID,
        "Authorization": f"Bearer {token}",
    }
    platform_ids = ",".join(PLATFORM_MAP.keys())
    body = f"""
fields name, platforms.id, genres.name, aggregated_rating, total_rating,
       cover.url, summary, first_release_date, game_modes.name;
where total_rating > 70 & platforms = ({platform_ids});
sort total_rating desc;
limit {limit};
"""

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "https://api.igdb.com/v4/games",
            headers=headers,
            data=body,
        )
        response.raise_for_status()
        games = response.json()

    conn = await asyncpg.connect(DB_URL, timeout=10.0)
    synced = 0
    skipped_embeddings = 0
    try:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        await conn.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

        for game in games:
            platforms = [
                PLATFORM_MAP[str(platform["id"])]
                for platform in game.get("platforms", [])
                if str(platform.get("id")) in PLATFORM_MAP
            ]
            if not platforms:
                continue

            genres = [genre["name"] for genre in game.get("genres", []) if genre.get("name")]
            embedding = _embedding_for(game, genres)
            if embedding is None:
                skipped_embeddings += 1

            multiplayer = any(
                mode.get("name", "").lower() in {"multiplayer", "co-operative", "massively multiplayer online"}
                for mode in game.get("game_modes", [])
            )

            if embedding:
                await conn.execute(
                    """
                    INSERT INTO games
                      (id, title, platforms, genres, metacritic, cover_image,
                       description, release_date, embedding, multiplayer)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::vector,$10)
                    ON CONFLICT (id) DO UPDATE
                    SET title = EXCLUDED.title,
                        platforms = EXCLUDED.platforms,
                        genres = EXCLUDED.genres,
                        metacritic = EXCLUDED.metacritic,
                        cover_image = EXCLUDED.cover_image,
                        description = EXCLUDED.description,
                        release_date = EXCLUDED.release_date,
                        embedding = EXCLUDED.embedding,
                        multiplayer = EXCLUDED.multiplayer,
                        updated_at = NOW()
                    """,
                    str(game["id"]),
                    game["name"],
                    platforms,
                    genres,
                    int(game.get("aggregated_rating") or game.get("total_rating") or 0),
                    _cover_url(game),
                    game.get("summary", ""),
                    _release_date(game.get("first_release_date")),
                    embedding,
                    multiplayer,
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO games
                      (id, title, platforms, genres, metacritic, cover_image,
                       description, release_date, multiplayer)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                    ON CONFLICT (id) DO UPDATE
                    SET title = EXCLUDED.title,
                        platforms = EXCLUDED.platforms,
                        genres = EXCLUDED.genres,
                        metacritic = EXCLUDED.metacritic,
                        cover_image = EXCLUDED.cover_image,
                        description = EXCLUDED.description,
                        release_date = EXCLUDED.release_date,
                        multiplayer = EXCLUDED.multiplayer,
                        updated_at = NOW()
                    """,
                    str(game["id"]),
                    game["name"],
                    platforms,
                    genres,
                    int(game.get("aggregated_rating") or game.get("total_rating") or 0),
                    _cover_url(game),
                    game.get("summary", ""),
                    _release_date(game.get("first_release_date")),
                    multiplayer,
                )
            synced += 1
    finally:
        await conn.close()

    return {
        "synced_games": synced,
        "igdb_results": len(games),
        "skipped_embeddings": skipped_embeddings,
    }


if __name__ == "__main__":
    print(asyncio.run(sync_games_to_db()))
