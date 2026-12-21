"""Routes for the profile. They check the request shape and call services.profiles for every rule."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StrictFloat, StrictInt
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.db.models import Profile, User
from app.services import profiles

router = APIRouter(prefix="/api/profile")


class ProfileIn(BaseModel):
    """Shape only. Which fields are required, and every value rule, are checked in the service."""
    model_config = ConfigDict(extra="forbid")

    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = None
    budget: StrictInt | None = None
    lat: StrictFloat | StrictInt | None = None
    lng: StrictFloat | StrictInt | None = None


def _profile_out(db: Db, profile: Profile, notices: list[str] | None = None) -> dict:
    return {
        "profile": {
            "diet": profile.diet,
            "allergens": profile.allergens,
            "unrecognised_allergens": profiles.unrecognised(profile.allergens),
            "city": profile.city,
            "address": profile.address,
            "lat": float(profile.lat),
            "lng": float(profile.lng),
            "location": "city_centre" if profiles.is_city_centre(db, profile) else "my_location",
            "budget": profile.default_budget,
        },
        "notices": notices or [],
    }


@router.get("/options")
def options() -> dict:
    return profiles.options()


@router.get("")
def get_profile(user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return _profile_out(db, profiles.get_profile(db, user.id))


@router.put("")
def put_profile(body: ProfileIn, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    saved = profiles.save_profile(db, user.id, body.model_dump(exclude_unset=True))
    return _profile_out(db, saved.profile, saved.notices)
