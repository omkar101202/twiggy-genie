"""Seed restaurants and dishes from backend/data/*.json.

- Every row is validated first. Any bad row stops the seed with its id and problem; nothing is skipped.
- Restaurants load before dishes, in one transaction, as upserts keyed on the supplied ids.
- Safe to rerun: catalogue rows are updated in place, nothing is deleted, user data is untouched.
- Dataset text is stored as data. Descriptions go only to raw_description.

Run from backend/:  .venv\\Scripts\\python.exe -m app.db.seed
"""
import json
import math
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from app.db.models import CITIES, Dish, Restaurant
from app.guardrails.allergens import infer_from_name, normalise
from app.guardrails.untrusted_text import MAX_DISH_NAME, MAX_RESTAURANT_NAME, clean_name

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
EXPECTED_RESTAURANTS = 120
EXPECTED_DISHES = 3000

RESTAURANT_FIELDS = {"id", "name", "city", "cuisine", "description", "lat", "lng", "rating",
                     "open_hours", "is_open", "price_band"}
DISH_FIELDS = {"id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level", "allergens",
               "price", "prep_minutes", "rating"}


class SeedError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__(f"{len(problems)} problem(s) in the dataset")
        self.problems = problems


@dataclass
class Prepared:
    restaurants: list[dict] = field(default_factory=list)
    dishes: list[dict] = field(default_factory=list)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)) and math.isfinite(v)


def _decimal(v, places: int) -> Decimal | None:
    d = Decimal(str(v))
    return d if d == round(d, places) else None


def _text(row: dict, key: str, problems: list[str], rid: str) -> str | None:
    v = row.get(key)
    if not isinstance(v, str) or not v.strip():
        problems.append(f"{rid}: {key} must be non-empty text, got {v!r}")
        return None
    return v


def _check_fields(row: dict, expected: set[str], required: set[str], rid: str, problems: list[str]) -> None:
    missing = required - row.keys()
    extra = row.keys() - expected
    if missing:
        problems.append(f"{rid}: missing field(s) {sorted(missing)}")
    if extra:
        problems.append(f"{rid}: unexpected field(s) {sorted(extra)}")


def prepare_restaurant(row: dict, problems: list[str]) -> dict | None:
    rid = row.get("id") if isinstance(row.get("id"), str) else f"restaurant {row.get('id')!r}"
    start = len(problems)
    _check_fields(row, RESTAURANT_FIELDS, RESTAURANT_FIELDS, rid, problems)
    if not (isinstance(row.get("id"), str) and re.fullmatch(r"R\d{3}", row["id"])):
        problems.append(f"{rid}: id must look like R001")
    name = _text(row, "name", problems, rid)
    cuisine = _text(row, "cuisine", problems, rid)
    desc = row.get("description")
    if not isinstance(desc, str):
        problems.append(f"{rid}: description must be text")
    if row.get("city") not in CITIES:
        problems.append(f"{rid}: city {row.get('city')!r} is not one of {list(CITIES)}")
    lat, lng, rating = row.get("lat"), row.get("lng"), row.get("rating")
    if not (_is_num(lat) and -90 <= lat <= 90 and _decimal(lat, 5) is not None):
        problems.append(f"{rid}: lat {lat!r} must be a number between -90 and 90 with at most 5 decimals")
    if not (_is_num(lng) and -180 <= lng <= 180 and _decimal(lng, 5) is not None):
        problems.append(f"{rid}: lng {lng!r} must be a number between -180 and 180 with at most 5 decimals")
    if not (_is_num(rating) and 0 <= rating <= 5 and _decimal(rating, 1) is not None):
        problems.append(f"{rid}: rating {rating!r} must be 0 to 5 with at most 1 decimal")
    oh = row.get("open_hours")
    if not (isinstance(oh, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d", oh)):
        problems.append(f"{rid}: open_hours {oh!r} must look like 10:00-23:00")
    if not isinstance(row.get("is_open"), bool):
        problems.append(f"{rid}: is_open must be true or false, got {row.get('is_open')!r}")
    pb = row.get("price_band")
    if not (_is_int(pb) and 1 <= pb <= 4):
        problems.append(f"{rid}: price_band {pb!r} must be a whole number 1 to 4")
    if len(problems) > start:
        return None
    clean, flagged = clean_name(name, MAX_RESTAURANT_NAME)
    return {
        "id": row["id"], "name": clean, "city": row["city"], "cuisine": cuisine.strip(),
        "rating": _decimal(rating, 1), "lat": _decimal(lat, 5), "lng": _decimal(lng, 5),
        "open_hours": oh, "is_open": row["is_open"], "price_band": pb,
        "raw_description": desc, "name_flagged": flagged,
    }


def prepare_dish(row: dict, restaurant_ids: set[str], problems: list[str]) -> dict | None:
    did = row.get("id") if isinstance(row.get("id"), str) else f"dish {row.get('id')!r}"
    start = len(problems)
    # allergens may be absent: that is recorded as allergens_known = false, not an error.
    _check_fields(row, DISH_FIELDS, DISH_FIELDS - {"allergens"}, did, problems)
    if not (isinstance(row.get("id"), str) and re.fullmatch(r"D\d{4}", row["id"])):
        problems.append(f"{did}: id must look like D0001")
    if row.get("restaurant_id") not in restaurant_ids:
        problems.append(f"{did}: restaurant_id {row.get('restaurant_id')!r} does not exist")
    name = _text(row, "name", problems, did)
    if row.get("veg_type") not in ("veg", "egg", "nonveg"):
        problems.append(f"{did}: veg_type {row.get('veg_type')!r} must be veg, egg or nonveg")
    if not isinstance(row.get("jain_friendly"), bool):
        problems.append(f"{did}: jain_friendly must be true or false, got {row.get('jain_friendly')!r}")
    sl = row.get("spice_level")
    if not (_is_int(sl) and 0 <= sl <= 5):
        problems.append(f"{did}: spice_level {sl!r} must be a whole number 0 to 5")
    price, prep, rating = row.get("price"), row.get("prep_minutes"), row.get("rating")
    if not (_is_int(price) and price > 0):
        problems.append(f"{did}: price {price!r} must be a whole number of rupees above 0")
    if not (_is_int(prep) and prep > 0):
        problems.append(f"{did}: prep_minutes {prep!r} must be a whole number above 0")
    if not (_is_num(rating) and 0 <= rating <= 5 and _decimal(rating, 1) is not None):
        problems.append(f"{did}: rating {rating!r} must be 0 to 5 with at most 1 decimal")
    known = "allergens" in row
    allergens: list[str] = []
    if known:
        raw = row["allergens"]
        if not (isinstance(raw, list) and all(isinstance(a, str) and a.strip() for a in raw)):
            problems.append(f"{did}: allergens must be a list of non-empty text, got {raw!r}")
        else:
            # Stored exactly as supplied (trimmed); never rewritten by the name check.
            allergens = [a.strip() for a in raw]
    if len(problems) > start:
        return None
    clean, flagged = clean_name(name, MAX_DISH_NAME)
    listed = set(normalise(allergens))
    inferred = [a for a in infer_from_name(clean) if a not in listed]
    return {
        "id": row["id"], "restaurant_id": row["restaurant_id"], "name": clean,
        "veg_type": row["veg_type"], "jain_friendly": row["jain_friendly"], "spice_level": sl,
        "allergens": allergens, "inferred_allergens": inferred, "allergens_known": known,
        "price": price, "prep_minutes": prep, "rating": _decimal(rating, 1), "name_flagged": flagged,
    }


def prepare(restaurants_raw, dishes_raw) -> Prepared:
    """Validate the whole dataset. Raises SeedError listing every bad row."""
    problems: list[str] = []
    if not isinstance(restaurants_raw, list) or not isinstance(dishes_raw, list):
        raise SeedError(["restaurants.json and dishes.json must each be a JSON list"])
    out = Prepared()
    seen: set = set()
    for row in restaurants_raw:
        if not isinstance(row, dict):
            problems.append(f"restaurant row {row!r}: not an object"); continue
        if row.get("id") in seen:
            problems.append(f"{row.get('id')}: duplicate restaurant id"); continue
        seen.add(row.get("id"))
        r = prepare_restaurant(row, problems)
        if r:
            out.restaurants.append(r)
    rids = {r["id"] for r in out.restaurants}
    seen = set()
    for row in dishes_raw:
        if not isinstance(row, dict):
            problems.append(f"dish row {row!r}: not an object"); continue
        if row.get("id") in seen:
            problems.append(f"{row.get('id')}: duplicate dish id"); continue
        seen.add(row.get("id"))
        d = prepare_dish(row, rids, problems)
        if d:
            out.dishes.append(d)
    if len(restaurants_raw) != EXPECTED_RESTAURANTS:
        problems.append(f"expected {EXPECTED_RESTAURANTS} restaurants, found {len(restaurants_raw)}")
    if len(dishes_raw) != EXPECTED_DISHES:
        problems.append(f"expected {EXPECTED_DISHES} dishes, found {len(dishes_raw)}")
    if problems:
        raise SeedError(problems)
    return out


def load_files(data_dir: Path = DATA_DIR) -> tuple[list, list]:
    with open(data_dir / "restaurants.json", encoding="utf-8") as f:
        restaurants = json.load(f)
    with open(data_dir / "dishes.json", encoding="utf-8") as f:
        dishes = json.load(f)
    return restaurants, dishes


def _upsert(conn: Connection, model, rows: list[dict]) -> None:
    table = model.__table__
    stmt = insert(table)
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.c.id],
        set_={c.name: stmt.excluded[c.name] for c in table.columns if c.name != "id"},
    )
    for i in range(0, len(rows), 500):
        conn.execute(stmt, rows[i:i + 500])


def seed(conn: Connection, prepared: Prepared) -> dict:
    """Write the prepared catalogue inside the caller's transaction and verify counts."""
    _upsert(conn, Restaurant, prepared.restaurants)
    _upsert(conn, Dish, prepared.dishes)
    n_r = conn.execute(select(func.count()).select_from(Restaurant)).scalar_one()
    n_d = conn.execute(select(func.count()).select_from(Dish)).scalar_one()
    if (n_r, n_d) != (EXPECTED_RESTAURANTS, EXPECTED_DISHES):
        raise SeedError([f"after seeding the database has {n_r} restaurants and {n_d} dishes, "
                         f"expected {EXPECTED_RESTAURANTS} and {EXPECTED_DISHES}"])
    return {
        "restaurants": n_r, "dishes": n_d,
        "closed": sum(not r["is_open"] for r in prepared.restaurants),
        "flagged_names": [r["id"] for r in prepared.restaurants if r["name_flagged"]]
        + [d["id"] for d in prepared.dishes if d["name_flagged"]],
        "inferred": {a: sum(a in d["inferred_allergens"] for d in prepared.dishes)
                     for a in sorted({a for d in prepared.dishes for a in d["inferred_allergens"]})},
        "allergens_unknown": sum(not d["allergens_known"] for d in prepared.dishes),
    }


def main() -> int:
    from app.core.settings import get_settings
    from app.db.session import make_engine

    try:
        prepared = prepare(*load_files())
    except SeedError as e:
        print(f"Seed stopped: {e}. Nothing was written.", file=sys.stderr)
        for p in e.problems:
            print("  " + p, file=sys.stderr)
        return 1
    engine = make_engine(get_settings().migration_url)
    try:
        with engine.begin() as conn:
            summary = seed(conn, prepared)
    except SeedError as e:
        print(f"Seed stopped and rolled back: {e}", file=sys.stderr)
        for p in e.problems:
            print("  " + p, file=sys.stderr)
        return 1
    print(f"Seeded {summary['restaurants']} restaurants and {summary['dishes']} dishes "
          f"({summary['closed']} closed).")
    print(f"Name check added allergens: {summary['inferred'] or 'none'}")
    print(f"Dishes without an allergens field: {summary['allergens_unknown']}")
    print(f"Flagged names: {summary['flagged_names'] or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
