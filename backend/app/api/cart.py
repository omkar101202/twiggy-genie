"""Routes for the cart. They read the request, load the profile and call services.cart.

PATCH /api/cart takes one of two bodies: a dish change ({"dish_id", ...}), or the cart page's extras
({"cutlery": true|false, "notes": "..."}, either or both). Mixing them is refused. Only the cart page
sees cutlery and notes; the MCP tools and Genie never do."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Discriminator, StrictBool, StrictInt, StrictStr, Tag
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.db.models import User
from app.services import cart, profiles

router = APIRouter(prefix="/api/cart")


class CartChangeIn(BaseModel):
    """Only dish_id is required. Defaults: quantity 1, mode "add", replace_cart false.
    Range rules (negative, above 20, mode) are checked in the service, with clear messages."""
    model_config = ConfigDict(extra="forbid")
    dish_id: StrictStr
    quantity: StrictInt = 1
    mode: StrictStr = "add"
    replace_cart: StrictBool = False
    exclude_allergens: list[StrictStr] = []


class CartExtrasIn(BaseModel):
    """Cutlery and notes for the restaurant. The 200-character limit is checked in the service."""
    model_config = ConfigDict(extra="forbid")
    cutlery: StrictBool | None = None
    notes: StrictStr | None = None


def _kind(body) -> str:
    keys = set(body) if isinstance(body, dict) else set(vars(body)) if isinstance(body, BaseModel) else set()
    return "extras" if "dish_id" not in keys and keys & {"cutlery", "notes"} else "item"


CartPatchIn = Annotated[Annotated[CartChangeIn, Tag("item")] | Annotated[CartExtrasIn, Tag("extras")],
                        Discriminator(_kind)]


@router.get("")
def get_cart(user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return cart.page_view(db, profiles.get_profile(db, user.id))


@router.patch("")
def change_cart(body: CartPatchIn, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    profile = profiles.get_profile(db, user.id)
    if isinstance(body, CartExtrasIn):
        return cart.set_extras(db, profile, cutlery=body.cutlery, notes=body.notes)
    return cart.change_item_for_page(db, profile, cart.CartChange(**body.model_dump()))


@router.delete("")
def empty_cart(user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return cart.empty_for_page(db, profiles.get_profile(db, user.id))
