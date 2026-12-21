"""Profile rules: diet, allergens, city, address, location and budget.

Every check lives here, so the web page and (later) the eval token use exactly the same rules.
Callers pass the fields they received as a plain dict; nothing is saved unless all of them pass.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session as Db

from app.core.errors import AppError
from app.db.models import CITIES, Profile, Restaurant
from app.guardrails import allergens as allergen_rules
from app.guardrails.diet import DIET_LABELS, DIETS
from app.guardrails.untrusted_text import clean_name
from app.services.geo import distance_km

REQUIRED_FIELDS = ("diet", "allergens", "city", "address")
CITY_ALIASES = {"bangalore": "Bengaluru"}
MAX_ALLERGENS = 20
MAX_ALLERGEN_LENGTH = 40
MAX_ADDRESS_LENGTH = 200
MAX_BUDGET = 100_000
MAX_DISTANCE_FROM_CENTRE_KM = 50
ALLERGEN_LABELS = {"dairy": "Dairy", "egg": "Egg", "fish": "Fish", "gluten": "Gluten", "peanut": "Peanut",
                   "shellfish": "Shellfish", "soy": "Soy", "tree_nut": "Tree nuts"}
_FIVE_PLACES = Decimal("0.00001")


@dataclass
class SavedProfile:
    profile: Profile
    notices: list[str] = field(default_factory=list)


def _invalid(message: str, next_step: str) -> AppError:
    return AppError("INVALID_PROFILE", message, next_step, status=422)


def options() -> dict:
    """What the profile page offers: diets, cities and the common allergens."""
    return {
        "diets": [{"value": d, "label": DIET_LABELS[d]} for d in DIETS],
        "cities": list(CITIES),
        "allergens": [{"value": a, "label": ALLERGEN_LABELS[a]} for a in allergen_rules.KNOWN],
        "limits": {"max_allergens": MAX_ALLERGENS, "max_allergen_length": MAX_ALLERGEN_LENGTH,
                   "max_address_length": MAX_ADDRESS_LENGTH},
    }


# --- single-field rules --------------------------------------------------------

def check_diet(value) -> str:
    diet = value.strip().lower() if isinstance(value, str) else None
    if diet not in DIETS:
        raise _invalid(f"Diet must be one of: {', '.join(DIETS)}.", "Pick one of those diets.")
    return diet


def match_city(value) -> str:
    """Case-insensitive; Bangalore is accepted as Bengaluru."""
    key = value.strip().lower() if isinstance(value, str) else ""
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    for city in CITIES:
        if city.lower() == key:
            return city
    raise _invalid(f"We only deliver in {', '.join(CITIES)}.", "Choose one of those cities.")


def check_allergens(value) -> list[str]:
    """Any text is accepted. Saved trimmed, lower-case, with aliases merged (Peanuts -> peanut)."""
    if not isinstance(value, list):
        raise _invalid("Allergens must be a list (it may be empty).", "Send a list of allergens.")
    if len(value) > MAX_ALLERGENS:
        raise _invalid(f"You can add at most {MAX_ALLERGENS} allergens.", "Remove some.")
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > MAX_ALLERGEN_LENGTH:
            raise _invalid(f"Each allergen must be 1 to {MAX_ALLERGEN_LENGTH} characters.",
                           "Remove empty or very long entries.")
    return allergen_rules.normalise(value)


def unrecognised(saved_allergens: list[str]) -> list[str]:
    """Saved allergens we have no list for: they can only be checked against dish names."""
    return [a for a in saved_allergens if a not in allergen_rules.KNOWN]


def check_address(value) -> str:
    if not isinstance(value, str) or len(value) > MAX_ADDRESS_LENGTH:
        raise _invalid(f"Address must be text of at most {MAX_ADDRESS_LENGTH} characters.",
                       "Shorten the address.")
    cleaned, _ = clean_name(value, MAX_ADDRESS_LENGTH)
    if not cleaned:
        raise _invalid("Address can't be empty.", "Type your delivery address.")
    return cleaned


def check_budget(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_BUDGET:
        raise _invalid(f"Budget must be a whole number of rupees from 1 to {MAX_BUDGET:,}, or empty.",
                       "Fix the budget or leave it empty.")
    return value


def _check_coordinates(lat, lng) -> tuple[float, float] | None:
    if lat is None and lng is None:
        return None
    for v in (lat, lng):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise _invalid("Send both lat and lng as numbers, or neither.", "Use the location button.")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise _invalid("Those coordinates are not on Earth.", "Use the location button.")
    return float(lat), float(lng)


# --- location ------------------------------------------------------------------

def city_centre(db: Db, city: str) -> tuple[Decimal, Decimal]:
    """The average position of the city's restaurants, rounded to 5 decimals."""
    lat, lng = db.execute(select(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
                          .where(Restaurant.city == city)).one()
    if lat is None:
        raise AppError("CITY_HAS_NO_RESTAURANTS", f"No restaurants are loaded for {city}.",
                       "Run the seed, then try again.", status=503)
    return (Decimal(lat).quantize(_FIVE_PLACES, ROUND_HALF_UP), Decimal(lng).quantize(_FIVE_PLACES, ROUND_HALF_UP))


def _choose_location(db: Db, city: str, coords: tuple[float, float] | None, notices: list[str]):
    centre = city_centre(db, city)
    if coords is None:
        return centre
    km = distance_km(coords[0], coords[1], float(centre[0]), float(centre[1]))
    if km > MAX_DISTANCE_FROM_CENTRE_KM:
        notices.append(f"Your location is {km:,.0f} km from {city}, so we used the city centre instead.")
        return centre
    return (Decimal(str(coords[0])).quantize(_FIVE_PLACES, ROUND_HALF_UP),
            Decimal(str(coords[1])).quantize(_FIVE_PLACES, ROUND_HALF_UP))


def is_city_centre(db: Db, profile: Profile) -> bool:
    return (profile.lat, profile.lng) == city_centre(db, profile.city)


# --- read and save -------------------------------------------------------------

def get_profile(db: Db, user_id: UUID) -> Profile:
    profile = db.get(Profile, user_id)
    if profile is None:
        raise AppError("PROFILE_NOT_SET", "You haven't set up your profile yet.",
                       "Add your diet, allergens, city and address on the profile page.", status=404)
    return profile


def validate(db: Db, fields: dict) -> tuple[dict, list[str]]:
    """Check every field. Returns the column values to save and any notices for the user."""
    missing = [f for f in REQUIRED_FIELDS if fields.get(f) is None]
    if missing:
        raise AppError("PROFILE_FIELDS_MISSING", f"These fields are required: {', '.join(missing)}.",
                       "Send diet, allergens (an empty list is fine), city and address together.", status=422)
    notices: list[str] = []
    city = match_city(fields["city"])
    values = {
        "diet": check_diet(fields["diet"]),
        "allergens": check_allergens(fields["allergens"]),
        "city": city,
        "address": check_address(fields["address"]),
        "default_budget": check_budget(fields.get("budget")),
    }
    coords = _check_coordinates(fields.get("lat"), fields.get("lng"))
    values["lat"], values["lng"] = _choose_location(db, city, coords, notices)
    return values, notices


def save_profile(db: Db, user_id: UUID, fields: dict) -> SavedProfile:
    """Replace the whole profile. Fields left out fall back to their defaults: no budget, city centre."""
    values, notices = validate(db, fields)
    stmt = insert(Profile).values(user_id=user_id, **values)
    db.execute(stmt.on_conflict_do_update(index_elements=[Profile.user_id],
                                          set_={**values, "updated_at": func.now()}))
    db.flush()
    profile = db.get(Profile, user_id, populate_existing=True)
    return SavedProfile(profile, notices)
