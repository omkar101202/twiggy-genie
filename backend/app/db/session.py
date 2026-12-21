from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.settings import get_settings, normalise_db_url

# Give up on an unreachable database after a few seconds instead of hanging the request.
CONNECT_TIMEOUT_SECONDS = 5


def make_engine(url: str | None = None, **kwargs) -> Engine:
    url = url or get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    kwargs.setdefault("connect_args", {"connect_timeout": CONNECT_TIMEOUT_SECONDS})
    return create_engine(normalise_db_url(url), pool_pre_ping=True, **kwargs)


@lru_cache
def get_engine() -> Engine:
    """The app's shared engine, created on first use. Tests replace it with their own."""
    return make_engine()
