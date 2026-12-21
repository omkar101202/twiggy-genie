from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.settings import get_settings, normalise_db_url


def make_engine(url: str | None = None, **kwargs) -> Engine:
    url = url or get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    return create_engine(normalise_db_url(url), pool_pre_ping=True, **kwargs)
