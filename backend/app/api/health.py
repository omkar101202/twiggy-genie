"""GET /api/health: is the app up, can it reach the database, and how much catalogue data is loaded."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from app.core.errors import AppError
from app.db.models import Dish, Restaurant
from app.db.session import get_engine

router = APIRouter()
log = logging.getLogger("twiggy")


def health_engine() -> Engine | None:
    # A missing or malformed DATABASE_URL must not crash the app; health reports it instead.
    try:
        return get_engine()
    except Exception as exc:
        log.warning("Database is not configured: %s", type(exc).__name__)
        return None


@router.get("/api/health")
def health(engine: Engine | None = Depends(health_engine)) -> dict:
    if engine is None:
        raise AppError("DATABASE_NOT_CONFIGURED", "The database is not set up.",
                       "Set DATABASE_URL in .env and restart the server.", status=503)
    try:
        with engine.connect() as conn:
            restaurants = conn.execute(select(func.count()).select_from(Restaurant)).scalar_one()
            dishes = conn.execute(select(func.count()).select_from(Dish)).scalar_one()
    except Exception as exc:
        # Only the error type is logged: driver messages can contain host names.
        log.warning("Database check failed: %s", type(exc).__name__)
        raise AppError("DATABASE_UNAVAILABLE", "The database can't be reached right now.",
                       "Try again in a minute.", status=503) from None
    return {"status": "ok", "database": "ok", "restaurants": restaurants, "dishes": dishes}
