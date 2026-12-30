"""Initialize a disposable SQLite dev database without Alembic installed."""
import asyncio
from .config import Settings
from .db import Base, database
from . import models


async def init():
    settings = Settings.from_env()
    if not settings.database_url.startswith("sqlite+aiosqlite:///"):
        raise RuntimeError("local_init is only for disposable SQLite databases; use Alembic otherwise")
    engine, _ = database(settings.database_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(init())
