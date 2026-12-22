"""Settings come only from environment variables (or a local .env), so the same code runs locally and on Vercel."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore", env_ignore_empty=True)

    app_env: str = "development"
    database_url: str = ""
    # Direct (non-pooled) connection for migrations and seeding. Falls back to database_url.
    database_url_direct: str = ""

    # Login sessions: how long they last, and whether the cookie is HTTPS-only (true when live).
    session_ttl_hours: int = 168
    session_cookie_secure: bool = False

    # Demo mode: every order is delivered in this many minutes (status, timeline and minutes left).
    # Empty or 0 means real ETAs. The order's saved eta_minutes always stays the real ETA.
    demo_delivery_minutes: int | None = None

    @property
    def migration_url(self) -> str:
        return self.database_url_direct or self.database_url


def normalise_db_url(url: str) -> str:
    """Neon gives postgres:// or postgresql:// URLs; SQLAlchemy needs the psycopg driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
