from collections import defaultdict, deque
import hashlib
import hmac
import secrets
import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from .models import LoginSession, User

COOKIE = "pb_session"
LIFETIME = 60 * 60 * 12


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    value = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)
    return f"{salt.hex()}:{value.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt, _ = encoded.split(":")
        return hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), encoded)
    except (ValueError, TypeError):
        return False


async def get_db(request: Request):
    async with request.app.state.sessions() as db:
        async with db.begin():
            yield db


DB = Annotated[AsyncSession, Depends(get_db, scope="function")]


async def identity(request: Request, db: DB) -> tuple[User, LoginSession]:
    raw = request.cookies.get(COOKIE, "")
    session = await db.get(LoginSession, token_hash(raw)) if raw else None
    if not session or session.expires <= int(time.time()):
        raise HTTPException(401, "Sign in required")
    user = await db.get(User, session.user_id)
    if not user or not user.active or (user.password_hash == "!local-only" and not request.app.state.settings.local_enabled):
        raise HTTPException(401, "Sign in required")
    return user, session


Identity = Annotated[tuple[User, LoginSession], Depends(identity)]


def check_origin(request: Request):
    if request.headers.get("origin") != request.app.state.settings.public_origin:
        raise HTTPException(403, "Origin denied")


async def mutation(request: Request, auth: Identity):
    check_origin(request)
    if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), auth[1].csrf):
        raise HTTPException(403, "Invalid CSRF token")
    return auth[0]


Actor = Annotated[User, Depends(mutation)]


class LoginThrottle:
    """Sliding-window brute-force protection bound per FastAPI app instance."""

    def __init__(self, *, window_seconds: int = 300, max_email_failures: int = 6, max_host_failures: int = 24):
        self.window = window_seconds
        self.max_email = max_email_failures
        self.max_host = max_host_failures
        self._by_account: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._by_host: dict[str, deque[float]] = defaultdict(deque)

    @staticmethod
    def client_ip(request: Request) -> str:
        return request.client.host if request.client and request.client.host else "unknown"

    def _prune(self, bucket: deque[float], cutoff: float):
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def check(self, request: Request, email: str, now: float | None = None):
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window
        host = self.client_ip(request)
        key = (host, email.strip().lower())
        acct = self._by_account[key]
        h_bucket = self._by_host[host]
        self._prune(acct, cutoff)
        self._prune(h_bucket, cutoff)
        if len(acct) >= self.max_email or len(h_bucket) >= self.max_host:
            raise HTTPException(
                429,
                "Too many failed login attempts. Retry later.",
                headers={"Retry-After": str(self.window)},
            )

    def record_failure(self, request: Request, email: str, now: float | None = None):
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window
        host = self.client_ip(request)
        key = (host, email.strip().lower())
        if len(self._by_account) > 2048:
            for k in [k for k, q in self._by_account.items() if not q or q[-1] <= cutoff]:
                del self._by_account[k]
            while len(self._by_account) > 2048:
                self._by_account.pop(next(iter(self._by_account)))
        if len(self._by_host) > 1024:
            for h in [h for h, q in self._by_host.items() if not q or q[-1] <= cutoff]:
                del self._by_host[h]
            while len(self._by_host) > 1024:
                self._by_host.pop(next(iter(self._by_host)))
        self._by_account[key].append(ts)
        self._by_host[host].append(ts)

    def reset_account(self, request: Request, email: str):
        self._by_account.pop((self.client_ip(request), email.strip().lower()), None)
