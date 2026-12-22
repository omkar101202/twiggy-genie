"""Routes for previewing, placing and reading orders. They read the request and call services.orders.
Requests never carry prices or totals: the server calculates them."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.db.models import User
from app.services import orders, profiles

router = APIRouter(prefix="/api/orders")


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


@router.post("/{order_id}/cancel")
def cancel_order(order_id: str, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return orders.cancel(db, user.id, order_id)
