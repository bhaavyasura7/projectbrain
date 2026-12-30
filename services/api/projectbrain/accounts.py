import asyncio
import getpass
import re
from uuid import uuid4

from sqlalchemy import select
from .models import User
from .security import password_hash
from .db import database
from .config import Settings


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Invalid email address")
    return value


async def add_user(db, email: str, name: str, password: str):
    email = normalize_email(email)
    name = name.strip()
    if not 12 <= len(password) <= 128 or not 1 <= len(name) <= 100:
        raise ValueError("Use a display name and a password of 12–128 characters")
    if await db.scalar(select(User).where(User.email == email)):
        raise ValueError("Account already exists")
    user = User(id=str(uuid4()), name=name, email=email, password_hash=await asyncio.to_thread(password_hash, password))
    db.add(user)
    await db.flush()
    return user


async def setup(email, name, password):
    engine, sessions = database(Settings.from_env().database_url)
    try:
        async with sessions.begin() as db:
            user = await add_user(db, email, name, password)
            print("Created account:", user.email)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    email = input("Email: ")
    name = input("Display name: ")
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords differ")
    asyncio.run(setup(email, name, password))
