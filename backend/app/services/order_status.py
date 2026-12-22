"""An order's status, worked out from the clock. This is the one place the lifecycle rules live:
the REST routes and the MCP tools (track_order, cancel_order) all call status_of().

- No background worker: the status comes from the time since placed_at and the delivery time.
- Delivery time = the order's saved eta_minutes, or DEMO_DELIVERY_MINUTES when that is set (the
  saved eta_minutes always stays the real ETA).
- Stages, as shares of the delivery time: PLACED from 0, ACCEPTED from 10%, PREPARING from 20%,
  OUT_FOR_DELIVERY from 60%, DELIVERED from 100%. A cancelled order is CANCELLED.
- Cancelling is allowed only in PLACED and ACCEPTED.
- `now` is always the database's time, passed in by the caller.
"""
import math
from datetime import datetime, timedelta

from app.core.settings import get_settings

STAGES = [("PLACED", 0.0), ("ACCEPTED", 0.1), ("PREPARING", 0.2), ("OUT_FOR_DELIVERY", 0.6), ("DELIVERED", 1.0)]
CANCELLABLE = ("PLACED", "ACCEPTED")
CANCELLED = "CANCELLED"
FINISHED = ("DELIVERED", CANCELLED)


def demo_minutes() -> int | None:
    value = get_settings().demo_delivery_minutes
    return value if value and value > 0 else None


def delivery_minutes(eta_minutes: int) -> int:
    return demo_minutes() or eta_minutes


def _stage_at(start: datetime, total: timedelta, moment: datetime) -> str:
    current = STAGES[0][0]
    for name, share in STAGES:
        if moment >= start + total * share:
            current = name
    return current


def status_of(placed_at: datetime, eta_minutes: int, cancelled_at: datetime | None, now: datetime) -> dict:
    """Status, timeline, minutes left and whether it can be cancelled, at database time `now`."""
    minutes = delivery_minutes(eta_minutes)
    total = timedelta(minutes=minutes)
    timeline = [{"status": name, "at": (placed_at + total * share).isoformat()} for name, share in STAGES]

    if cancelled_at is not None:
        reached = _stage_at(placed_at, total, cancelled_at)
        kept = timeline[:[n for n, _ in STAGES].index(reached) + 1]
        timeline = [{**t, "reached": True} for t in kept] + [
            {"status": CANCELLED, "at": cancelled_at.isoformat(), "reached": True}]
        return {"status": CANCELLED, "timeline": timeline, "minutes_left": 0, "can_cancel": False,
                "delivery_minutes": minutes, "demo_mode": demo_minutes() is not None}

    status = _stage_at(placed_at, total, now)
    for t, (_, share) in zip(timeline, STAGES):
        t["reached"] = now >= placed_at + total * share
    left = (placed_at + total - now).total_seconds()
    return {"status": status, "timeline": timeline, "minutes_left": max(0, math.ceil(left / 60)),
            "can_cancel": status in CANCELLABLE, "delivery_minutes": minutes,
            "demo_mode": demo_minutes() is not None}
