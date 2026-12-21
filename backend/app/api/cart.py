"""Routes for the cart. They read the request, load the profile and call services.cart."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr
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


@router.get("")
def get_cart(user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return cart.get(db, profiles.get_profile(db, user.id))


@router.patch("")
def change_cart(body: CartChangeIn, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    profile = profiles.get_profile(db, user.id)
    return cart.change_item(db, profile, cart.CartChange(**body.model_dump()))


@router.delete("")
def empty_cart(user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return cart.empty(db, profiles.get_profile(db, user.id))
