"""Routes for previewing, placing and reading orders. They read the request and call services.orders.
Requests never carry prices or totals: the server calculates them.
GET /api/orders/:id/stream sends the order live (server-sent events); when to read it again is decided
in services/order_status.py."""
import logging
import time

import anyio
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.core.errors import AppError, error_body
from app.core.streaming import HEADERS, run_in_db, sse
from app.db.models import User
from app.mcp_server.db import session
from app.services import order_status, orders, profiles

router = APIRouter(prefix="/api/orders")
log = logging.getLogger("twiggy.orders")


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_total: StrictInt | None = None


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: StrictStr


@router.post("/preview")
def preview_order(body: PreviewIn | None = None, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    profile = profiles.get_profile(db, user.id)
    sent = body is not None and "max_total" in body.model_fields_set and body.max_total is not None
    return orders.preview(db, profile, body.max_total if sent else orders.UNSET)


@router.post("")
def place_order(body: PlaceIn, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    profile = profiles.get_profile(db, user.id)
    return orders.place(db, profile, body.confirmation_id)


@router.get("")
def list_orders(user: User = Depends(current_user), db: Db = DbDep) -> list[dict]:
    return orders.list_orders(db, user.id)


@router.get("/{order_id}")
def get_order(order_id: str, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return orders.get_order(db, user.id, order_id)


def _stream_user(request: Request):
    """The login cookie's user, checked in its own short session, so a long stream holds no connection."""
    with session(request.app) as db:
        return current_user(request, db).id


async def _order_events(app, user_id, order_id: str, first: dict):
    """status (the order, when its status, minutes left or cancel option changes), then end (delivered or
    cancelled) or reconnect (after STREAM_SECONDS; the browser opens a new stream). Between reads, a
    comment line keeps the connection alive. If reading fails midway, an error event ends the stream and
    the browser goes back to polling."""
    deadline = time.monotonic() + order_status.STREAM_SECONDS
    live, last = first, None
    yield "retry: 2000\n\n"
    while True:
        key = (live["status"], live["minutes_left"], live["can_cancel"])
        if key != last:
            yield sse("status", {k: v for k, v in live.items() if k != "next_change_in"})
            last = key
        if live["next_change_in"] is None:
            yield sse("end", {"status": live["status"]})
            return
        left = deadline - time.monotonic()
        if left <= 0:
            yield sse("reconnect", {})
            return
        await anyio.sleep(order_status.stream_wait(live["next_change_in"], left))
        yield ": still here\n\n"
        try:
            live = await run_in_db(app, lambda db: orders.live_order(db, user_id, order_id))
        except AppError as e:
            yield sse("error", error_body(e.code, e.message, e.next_step))
            return
        except Exception as e:  # never show details; the browser falls back to polling
            log.warning("Order stream read failed: %s", type(e).__name__)
            yield sse("error", error_body("TRACKING_UNAVAILABLE", "Live tracking stopped.",
                                          "The page keeps checking your order every few seconds."))
            return


@router.get("/{order_id}/stream")
async def stream_order(order_id: str, request: Request, user_id=Depends(_stream_user)):
    """Live tracking. The order is checked first, so a missing or another user's order is a normal 404."""
    app = request.app
    first = await run_in_db(app, lambda db: orders.live_order(db, user_id, order_id))
    return StreamingResponse(_order_events(app, user_id, order_id, first), media_type="text/event-stream",
                             headers=HEADERS)


@router.post("/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return orders.cancel(db, user.id, order_id)
