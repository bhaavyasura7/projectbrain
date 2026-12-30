from dataclasses import dataclass
import os
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    database_url: str
    secure_cookie: bool = True
    public_origin: str = "https://localhost"

    local_key: str = ""

    @property
    def local_enabled(self):
        parsed = urlparse(self.public_origin)
        return (
            not self.secure_cookie
            and parsed.scheme == "http"
            and parsed.hostname in ("localhost", "127.0.0.1")
            and bool(parsed.netloc)
            and len(self.local_key) == 64
        )

    @classmethod
    def from_env(cls) -> "Settings":
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL must be set")
        return cls(
            database_url=url,
            local_key=os.environ.get("PB_LOCAL_KEY", ""),
            secure_cookie=os.environ.get("PB_INSECURE_LOCAL_COOKIE") != "1",
            public_origin=os.environ.get("PB_PUBLIC_ORIGIN", "https://localhost").rstrip("/"),
        )
