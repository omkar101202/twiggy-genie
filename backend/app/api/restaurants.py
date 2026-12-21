"""Routes for search and menus. They read the query, load the profile and call services.catalogue."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.db.models import User
from app.services import catalogue, profiles

router = APIRouter(prefix="/api/restaurants")


@router.get("")
def search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] = Query(default=[]),
    limit: int | None = None,
    dishes_per_restaurant: int | None = None,
    user: User = Depends(current_user),
    db: Db = DbDep,
) -> dict:
    profile = profiles.get_profile(db, user.id)
    filters = catalogue.SearchFilters(
        query=query, cuisine=cuisine, veg_only=veg_only, max_price=max_price, min_rating=min_rating,
        max_eta_minutes=max_eta_minutes, min_spice=min_spice, max_spice=max_spice,
        exclude_allergens=exclude_allergens, limit=limit, dishes_per_restaurant=dishes_per_restaurant,
    )
    return catalogue.search(db, profile, filters)


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    exclude_allergens: list[str] = Query(default=[]),
    user: User = Depends(current_user),
    db: Db = DbDep,
) -> dict:
    profile = profiles.get_profile(db, user.id)
    return catalogue.get_menu(db, profile, restaurant_id, exclude_allergens)
