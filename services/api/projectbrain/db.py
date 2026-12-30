from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def database(url: str):
    if url.startswith("sqlite"):
        engine = create_async_engine(url, pool_pre_ping=True)
        @event.listens_for(engine.sync_engine, "connect")
        def sqlite_constraints(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    else:
        engine = create_async_engine(url, pool_size=15, max_overflow=20, pool_pre_ping=False)
    return engine, async_sessionmaker(engine, expire_on_commit=False)
