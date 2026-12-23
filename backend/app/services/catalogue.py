"""Search and menus.

Every result is built from structured fields. Raw descriptions never leave the database.
Search runs in steps so that, when nothing is left, it can say which limit removed the dishes.
"""
import re
from dataclasses import dataclass, field, replace

from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from app.core.errors import AppError
from app.db.models import Dish, Profile, Restaurant
from app.guardrails import allergens as allergen_rules
from app.guardrails import requests as request_rules
from app.guardrails.diet import diet_block_reason
from app.services import eta
from app.services.geo import distance_km

DEFAULT_RESTAURANTS = 10
MAX_RESTAURANTS = 20
DEFAULT_DISHES_PER_RESTAURANT = 5
MAX_DISHES_PER_RESTAURANT = 10
MAX_QUERY_LENGTH = 100
MAX_EXTRA_ALLERGENS = 20
MAX_ALLERGEN_LENGTH = 40


@dataclass
class SearchFilters:
    query: str | None = None
    cuisine: str | None = None
    veg_only: bool = False
    max_price: int | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    exclude_allergens: list[str] = field(default_factory=list)
    limit: int | None = None
    dishes_per_restaurant: int | None = None


# --- checking the filters --------------------------------------------------------

def _invalid(message: str) -> AppError:
    return AppError("INVALID_FILTER", message, "Change that filter and search again.", status=422)


def _whole(value, name: str, low: int, high: int | None = None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < low or (high is not None and value > high):
        limit = f"{low} to {high}" if high is not None else f"at least {low}"
        raise _invalid(f"{name} must be a whole number, {limit}.")


def check_extra_allergens(terms) -> list[str]:
    """Extra allergens for one search or menu. They only ever add to the profile's."""
    if terms is None:
        return []
    if not isinstance(terms, list) or len(terms) > MAX_EXTRA_ALLERGENS:
        raise _invalid(f"Give at most {MAX_EXTRA_ALLERGENS} extra allergens.")
    for t in terms:
        if not isinstance(t, str) or not t.strip() or len(t.strip()) > MAX_ALLERGEN_LENGTH:
            raise _invalid(f"Each extra allergen must be 1 to {MAX_ALLERGEN_LENGTH} characters.")
    return terms


def check_filters(f: SearchFilters) -> None:
    if f.query is not None and len(f.query) > MAX_QUERY_LENGTH:
        raise _invalid(f"Search text can be at most {MAX_QUERY_LENGTH} characters.")
    if f.cuisine is not None and len(f.cuisine) > MAX_QUERY_LENGTH:
        raise _invalid(f"Cuisine can be at most {MAX_QUERY_LENGTH} characters.")
    _whole(f.max_price, "Maximum price", 1)
    _whole(f.max_eta_minutes, "Maximum delivery time", 1)
    _whole(f.min_spice, "Minimum spice", 0, 5)
    _whole(f.max_spice, "Maximum spice", 0, 5)
    if f.min_spice is not None and f.max_spice is not None and f.min_spice > f.max_spice:
        raise _invalid(f"Minimum spice ({f.min_spice}) is above maximum spice ({f.max_spice}).")
    if f.min_rating is not None and (isinstance(f.min_rating, bool) or not 0 <= f.min_rating <= 5):
        raise _invalid("Minimum rating must be 0 to 5.")
    _whole(f.limit, "Number of restaurants", 1, MAX_RESTAURANTS)
    _whole(f.dishes_per_restaurant, "Dishes per restaurant", 1, MAX_DISHES_PER_RESTAURANT)
    check_extra_allergens(f.exclude_allergens)


# --- text matching ---------------------------------------------------------------

_PLAIN_WORD = re.compile(r"[a-z0-9]+")


def _stem(word: str) -> str:
    """Singular and plural count as the same word: momos=momo, curries=curry, dishes=dish."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _words(text: str) -> list[tuple[str, str]]:
    return [(w, _stem(w)) for w in _PLAIN_WORD.findall(text.lower())]


def _term_matches(term: str, text: str) -> bool:
    """One typed word against one name. % and _ are ordinary characters, never wildcards."""
    if _PLAIN_WORD.fullmatch(term):
        stem = _stem(term)
        return any(s == stem or (len(term) >= 3 and w.startswith(term)) for w, s in _words(text))
    return term in text.lower()


def _all_terms_match(terms: list[str], names: list[str]) -> bool:
    """Each typed word must match at least one of the names (dish, cuisine or restaurant)."""
    return all(any(_term_matches(t, n) for n in names) for t in terms)


# --- building results ------------------------------------------------------------

def _label(term: str) -> str:
    return term.replace("_", " ")


def dish_allergens(dish: Dish) -> list[str]:
    """The dish's effective allergens: the dataset list plus the name check."""
    return sorted(set(allergen_rules.normalise(dish.allergens)) | set(dish.inferred_allergens))


def dish_problems(dish: Dish, r: Restaurant, profile: Profile, terms: list[str]) -> list[tuple[str, str]]:
    """Every reason this user can't order this dish now, as (code, short reason). Empty means OK.
    The menu, the search and the cart all use this one check."""
    problems = []
    if r.city != profile.city:
        problems.append(("OUT_OF_CITY", "outside your delivery city"))
    if not r.is_open:
        problems.append(("RESTAURANT_CLOSED", "restaurant is closed"))
    diet = diet_block_reason(profile.diet, dish.veg_type, dish.jain_friendly)
    if diet:
        problems.append(("DIET_NOT_ALLOWED", diet))
    blocking = allergen_rules.blocking_allergens(dish.name, dish.allergens, dish.inferred_allergens,
                                                 dish.allergens_known, terms)
    if blocking == [allergen_rules.UNKNOWN]:
        problems.append(("ALLERGENS_UNKNOWN", "its allergens are unknown"))
    elif blocking:
        problems.append(("ALLERGEN_BLOCKED", "contains or may contain " + ", ".join(_label(b) for b in blocking)))
    return problems


def _block_reason(dish: Dish, r: Restaurant, profile: Profile, terms: list[str]) -> str | None:
    return "; ".join(reason for _, reason in dish_problems(dish, r, profile, terms)) or None


def dish_view(dish: Dish, r: Restaurant, profile: Profile, terms: list[str], eta_minutes: int) -> dict:
    reason = _block_reason(dish, r, profile, terms)
    return {
        "id": dish.id, "name": dish.name, "price": dish.price, "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level,
        "allergens": dish_allergens(dish), "rating": float(dish.rating), "prep_minutes": dish.prep_minutes,
        "eta_minutes": eta_minutes, "allowed": reason is None, "blocked_reason": reason,
    }


def restaurant_view(r: Restaurant, profile: Profile) -> dict:
    km = distance_km(float(r.lat), float(r.lng), float(profile.lat), float(profile.lng))
    return {
        "id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": float(r.rating),
        "price_band": r.price_band, "open_hours": r.open_hours, "is_open": r.is_open, "distance_km": round(km, 1),
    }


def _dish_eta(dish: Dish, r: Restaurant, profile: Profile) -> int:
    return eta.eta_minutes(dish.prep_minutes, r.lat, r.lng, profile.lat, profile.lng)


def _rank(view: dict) -> tuple:
    # Best match: highest-rated dish, then fastest delivery, then cheapest.
    return (-view["rating"], view["eta_minutes"], view["price"], view["id"])


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}es" if word.endswith("sh") else f"{n} {word}s"


def explain(f: SearchFilters, city: str, matched: int, removed: list[dict]) -> str:
    """One plain sentence saying why a search found nothing."""
    query = (f.query or "").strip()
    cuisine = (f.cuisine or "").strip()
    if matched == 0:
        if query and cuisine:
            return f'Nothing in {city} matches "{query}" with {cuisine} cuisine.'
        if query:
            return f'Nothing in {city} matches "{query}": no dish, cuisine or restaurant name there has those words.'
        if cuisine:
            return f"There are no {cuisine} restaurants in {city}."
        return f"There are no dishes in {city}."
    if query:
        start = f'{_plural(matched, "dish")} {"matches" if matched == 1 else "match"} "{query}" in {city}'
    elif cuisine:
        start = f"{city} has {_plural(matched, 'dish')} with {cuisine} cuisine"
    else:
        start = f"{city} has {_plural(matched, 'dish')}"
    steps = [f"{r['label']} removed {r['count']}" for r in removed]
    return f"{start}, but {_join(steps)}, so none are left."


# --- search and menu -------------------------------------------------------------

def _diet_words_as_filters(f: SearchFilters) -> tuple[SearchFilters, list[str]]:
    """Diet and allergen words in the text or cuisine become filters (guardrails/requests.py)."""
    q, c = request_rules.search_words(f.query), request_rules.search_words(f.cuisine)
    moved = q.moved + c.moved
    if not moved:
        return f, []
    return replace(f, query=q.text, cuisine=c.text, veg_only=f.veg_only or q.veg_only or c.veg_only,
                   exclude_allergens=list(f.exclude_allergens or []) + q.allergens + c.allergens), moved


# Everyday (often Hinglish) food words that no dish name uses, and dish words that do. Only a hint for
# the next search: what may be added is still decided by the user's own words (guardrails/requests.py).
SEARCH_HINTS = {
    **dict.fromkeys(("roti", "rotis", "chapati", "chapatis", "chapathi", "phulka", "naan"),
                    ("paratha", "puri", "bhature")),
    **dict.fromkeys(("sabji", "sabzi", "subzi", "sabjee", "sabzee", "sabziyan"),
                    ("paneer", "aloo", "dal", "chole", "kadai")),
    **dict.fromkeys(("chawal", "chaawal", "pulao"), ("rice", "biryani", "khichdi")),
    **dict.fromkeys(("daal",), ("dal",)), **dict.fromkeys(("chana", "chhole", "chole"), ("chole",)),
    **dict.fromkeys(("murgh", "murg", "murga", "murgi"), ("chicken",)),
    **dict.fromkeys(("gosht",), ("mutton",)), **dict.fromkeys(("anda", "ande"), ("egg",)),
    **dict.fromkeys(("machli", "machhli", "machhi", "macchi"), ("fish",)),
    **dict.fromkeys(("jhinga", "jheenga"), ("prawn",)),
    **dict.fromkeys(("meetha", "mithai", "sweet", "sweets", "dessert", "desserts"),
                    ("gulab jamun", "rasmalai", "custard", "brownie")),
    **dict.fromkeys(("nashta", "breakfast", "tiffin"), ("idli", "dosa", "upma", "vada")),
    **dict.fromkeys(("combo", "combos", "meal", "meals"), ("thali",)),
}


def _word_hint(query_terms: list[str], pairs: list) -> dict | None:
    """When no dish matched every word: which words match on their own here, and dish words to try for the
    ones that don't, so the next search can find something ("roti sabji" -> paneer, dal). `pairs`: the
    dishes this user could order here (open restaurant, their diet), so every word suggested finds one."""
    if not query_terms:
        return None

    def finds(words: list[str]) -> bool:
        return any(_all_terms_match(words, [d.name, r.cuisine, r.name]) for d, r in pairs)
    found = [w for w in query_terms if finds([w])]
    instead = {w: tried for w in query_terms if w not in found and w in SEARCH_HINTS
               if (tried := [x for x in SEARCH_HINTS[w] if finds(x.split())])}
    words = list(dict.fromkeys(found + [x for v in instead.values() for x in v]))
    if not words or (len(query_terms) == 1 and not instead):
        return None
    return {"words_found_alone": found, "try_instead": instead, "search_again_with": words}


def search(db: Db, profile: Profile, f: SearchFilters) -> dict:
    """Restaurants in the user's city with their best safe dishes, and why dishes were left out."""
    check_filters(f)
    f, moved = _diet_words_as_filters(f)
    terms = allergen_rules.normalise(list(profile.allergens) + list(f.exclude_allergens or []))
    query_terms = (f.query or "").lower().split()
    cuisine_terms = (f.cuisine or "").lower().split()
    limit = f.limit or DEFAULT_RESTAURANTS
    per_restaurant = f.dishes_per_restaurant or DEFAULT_DISHES_PER_RESTAURANT

    restaurants = {r.id: r for r in db.scalars(select(Restaurant).where(Restaurant.city == profile.city))}
    cuisine_as_text = None
    if cuisine_terms and not any(_all_terms_match(cuisine_terms, [r.cuisine]) for r in restaurants.values()):
        # no restaurant here has that cuisine ("Paneer", "Biryani"): look for it in dish names instead
        cuisine_as_text = f.cuisine
        query_terms = list(dict.fromkeys(query_terms + cuisine_terms))
        f = replace(f, query=" ".join(query_terms), cuisine=None)
        cuisine_terms = []
    dishes = list(db.scalars(select(Dish).where(Dish.restaurant_id.in_(restaurants)).order_by(Dish.id))) \
        if restaurants else []

    pool = [(d, restaurants[d.restaurant_id]) for d in dishes
            if _all_terms_match(query_terms, [d.name, restaurants[d.restaurant_id].cuisine,
                                              restaurants[d.restaurant_id].name])
            and _all_terms_match(cuisine_terms, [restaurants[d.restaurant_id].cuisine])]
    matched = len(pool)
    word_hint = _word_hint(query_terms, [
        (d, restaurants[d.restaurant_id]) for d in dishes if restaurants[d.restaurant_id].is_open
        and diet_block_reason(profile.diet, d.veg_type, d.jain_friendly) is None]) if not pool else None
    removed: list[dict] = []
    etas = {d.id: _dish_eta(d, r, profile) for d, r in pool}

    def step(key: str, label: str, keep) -> list:
        nonlocal pool
        kept = [x for x in pool if keep(*x)]
        dropped = [x for x in pool if not keep(*x)]
        if dropped:
            removed.append({"by": key, "label": label, "count": len(dropped)})
        pool = kept
        return dropped

    step("diet", f"your {profile.diet} diet", lambda d, r: diet_block_reason(profile.diet, d.veg_type,
                                                                             d.jain_friendly) is None)
    if f.veg_only:
        step("veg_only", "the veg-only filter", lambda d, r: d.veg_type == "veg")
    blocking = {d.id: allergen_rules.blocking_allergens(d.name, d.allergens, d.inferred_allergens,
                                                        d.allergens_known, terms) for d, _ in pool}
    named = sorted({b for d, _ in pool for b in blocking[d.id]})
    step("allergens", f"your allergens ({', '.join(_label(n) for n in named)})", lambda d, r: not blocking[d.id])
    if f.max_price is not None:
        step("price", f"the ₹{f.max_price} price limit", lambda d, r: d.price <= f.max_price)
    if f.min_spice is not None or f.max_spice is not None:
        low, high = f.min_spice or 0, 5 if f.max_spice is None else f.max_spice
        step("spice", f"the spice range ({low} to {high})", lambda d, r: low <= d.spice_level <= high)
    if f.min_rating is not None:
        step("rating", f"the {f.min_rating:g}-star rating minimum", lambda d, r: float(r.rating) >= f.min_rating)
    if f.max_eta_minutes is not None:
        step("eta", f"the {f.max_eta_minutes}-minute delivery limit",
             lambda d, r: etas[d.id] <= f.max_eta_minutes)
    closed = step("closed", "closed restaurants", lambda d, r: r.is_open)

    grouped: dict[str, list[dict]] = {}
    for d, r in pool:
        grouped.setdefault(r.id, []).append(dish_view(d, r, profile, terms, etas[d.id]))
    results = []
    for rid, views in grouped.items():
        views.sort(key=_rank)
        results.append({**restaurant_view(restaurants[rid], profile), "eta_minutes": min(v["eta_minutes"] for v in views),
                        "matching_dishes": len(views), "dishes": views[:per_restaurant]})
    results.sort(key=lambda x: _rank(x["dishes"][0]))

    closed_counts: dict[str, int] = {}
    for _, r in closed:
        closed_counts[r.id] = closed_counts.get(r.id, 0) + 1
    closed_matches = sorted(({**restaurant_view(restaurants[rid], profile), "matching_dishes": n}
                             for rid, n in closed_counts.items()), key=lambda x: (-x["rating"], x["id"]))

    return {
        "city": profile.city,
        "results": results[:limit],
        "closed_matches": closed_matches,
        "funnel": {"matched": matched, "removed": [{"by": r["by"], "count": r["count"]} for r in removed],
                   "left": len(pool)},
        "explanation": None if pool else explain(f, profile.city, matched, removed),
        "used_as_filters": moved,
        "cuisine_searched_as_text": cuisine_as_text,
        "word_hint": word_hint,
        "searched": {"query": f.query, "cuisine": f.cuisine, "veg_only": f.veg_only,
                     "exclude_allergens": list(f.exclude_allergens or [])},
    }


def dish_name(db: Db, dish_id: str) -> str | None:
    dish = db.get(Dish, dish_id) if isinstance(dish_id, str) else None
    return dish.name if dish else None


def dish_vocabulary(db: Db) -> frozenset[str]:
    """The words that name dishes in the catalogue (guardrails/requests.py)."""
    return request_rules.dish_vocabulary(db.scalars(select(Dish.name)).all())


def dish_cards(db: Db, profile: Profile, dish_ids: list[str], exclude_allergens: list[str] | None = None) -> list[dict]:
    """Dishes by id, in the order given, for showing as cards: each one checked for this user like on a menu,
    with its restaurant. Unknown ids are left out."""
    terms = allergen_rules.normalise(list(profile.allergens) + check_extra_allergens(exclude_allergens))
    rows = db.execute(select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
                      .where(Dish.id.in_(dish_ids)))
    found = {d.id: (d, r) for d, r in rows}
    cards = []
    for dish_id in dish_ids:
        if dish_id in found:
            d, r = found[dish_id]
            cards.append({**dish_view(d, r, profile, terms, _dish_eta(d, r, profile)),
                          "restaurant": {"id": r.id, "name": r.name, "cuisine": r.cuisine}})
    return cards


def get_menu(db: Db, profile: Profile, restaurant_id: str, exclude_allergens: list[str] | None = None) -> dict:
    """Every dish of one restaurant, each marked allowed or blocked with the reason."""
    terms = allergen_rules.normalise(list(profile.allergens) + check_extra_allergens(exclude_allergens))
    r = db.get(Restaurant, restaurant_id)
    if r is None:
        raise AppError("RESTAURANT_NOT_FOUND", "That restaurant doesn't exist.",
                       "Search for restaurants and use an id from the results.", status=404)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id))
    return {
        **restaurant_view(r, profile),
        "outside_city": r.city != profile.city,
        "dishes": [dish_view(d, r, profile, terms, _dish_eta(d, r, profile)) for d in dishes],
    }
