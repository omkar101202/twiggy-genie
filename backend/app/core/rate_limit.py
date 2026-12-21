"""Request limits per key and minute, counted in the rate_limits table.

Counting in Postgres means every copy of the app (Vercel runs several) shares one count.
hit() commits straight away, so an attempt still counts when the request then fails,
for example on a wrong password.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError


def hit(db: Session, key: str, limit_per_minute: int) -> None:
    count = db.execute(text(
        "INSERT INTO rate_limits (key, window_start, count) "
        "VALUES (:key, date_trunc('minute', now()), 1) "
        "ON CONFLICT (key, window_start) DO UPDATE SET count = rate_limits.count + 1 "
        "RETURNING count"), {"key": key}).scalar_one()
    db.commit()
    if count > limit_per_minute:
        raise AppError("RATE_LIMITED", "Too many attempts.", "Wait a minute and try again.", status=429)
