"""The cart: one per user, one restaurant at a time, every rule checked here.

REST, the MCP add_to_cart tool and the chat all call this module, so the rules hold
however a dish is added, including direct API calls.

- Adding (or raising a quantity) runs every safety check: city, open, diet, allergens.
- Removing or lowering a quantity always works, even if the dish is unsafe now.
- One restaurant per cart: RESTAURANT_CONFLICT unless replace_cart. The new dish is
  checked first, so a refused dish never empties the old cart.
- Extra allergens only add to the profile's. They are saved even when the dish is
  refused, and clear only when the cart is emptied or an order is placed.
- Every change raises the cart version. The cart row is never deleted.
- Cutlery and notes for the restaurant are set only on the cart page (REST). They are untrusted text kept
  out of view(), so they never reach Genie or an MCP tool; no rule reads them. They clear like
  extra_allergens, and both are in the confirmation's cart hash.
"""
import re
from dataclasses import dataclass, field

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session as Db

from app.core.errors import AppError
from app.db.models import Cart, CartItem, Dish, Profile, Restaurant
from app.guardrails import allergens as allergen_rules
from app.services import catalogue, eta

MAX_QUANTITY = 20
MODES = ("add", "set")
MAX_DISH_ID_LENGTH = 20
MAX_NOTES_LENGTH = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")  # line breaks, tabs and other control characters


@dataclass
class CartChange:
    dish_id: str
    quantity: int = 1
    mode: str = "add"
    replace_cart: bool = False
    exclude_allergens: list[str] = field(default_factory=list)


# --- checking the request --------------------------------------------------------

def _invalid(code: str, message: str, next_step: str) -> AppError:
    return AppError(code, message, next_step, status=422)


def check_change(change: CartChange) -> list[str]:
    """Checks the request itself. Returns the extra allergens, normalised. Nothing is saved on failure."""
    if not isinstance(change.dish_id, str) or not change.dish_id.strip() or len(change.dish_id) > MAX_DISH_ID_LENGTH:
        raise _invalid("INVALID_DISH_ID", "Give the id of one dish, like D0001.",
                       "Use a dish id from a menu or search result.")
    q = change.quantity
    if isinstance(q, bool) or not isinstance(q, int):
        raise _invalid("INVALID_QUANTITY", "Quantity must be a whole number.", "Use a number from 0 to 20.")
    if q < 0:
        raise _invalid("INVALID_QUANTITY", "Quantity can't be negative.",
                       "Use 0 to remove the dish, or a number up to 20.")
    if change.mode not in MODES:
        raise _invalid("INVALID_MODE", 'Mode must be "add" or "set".',
                       'Use "add" to add to the current quantity or "set" for an exact number.')
    if not isinstance(change.replace_cart, bool):
        raise _invalid("INVALID_INPUT", "replace_cart must be true or false.", "Send true or false.")
    terms = change.exclude_allergens or []
    if not isinstance(terms, list) or len(terms) > catalogue.MAX_EXTRA_ALLERGENS:
        raise _invalid("INVALID_ALLERGENS", f"Give at most {catalogue.MAX_EXTRA_ALLERGENS} extra allergens.",
                       "Send fewer allergens.")
    for t in terms:
        if not isinstance(t, str) or not t.strip() or len(t.strip()) > catalogue.MAX_ALLERGEN_LENGTH:
            raise _invalid("INVALID_ALLERGENS",
                           f"Each extra allergen must be 1 to {catalogue.MAX_ALLERGEN_LENGTH} characters.",
                           "Fix the allergen list and try again.")
    return allergen_rules.normalise(terms)


# --- loading ---------------------------------------------------------------------

def lock_cart(db: Db, user_id) -> Cart:
    """The user's cart, created on first use and locked until the transaction ends,
    so two requests at once can't both pass the checks and break a limit."""
    db.execute(insert(Cart).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"]))
    return db.scalars(select(Cart).where(Cart.user_id == user_id).with_for_update()).one()


def _items(db: Db, cart: Cart) -> list[CartItem]:
    return list(db.scalars(select(CartItem).where(CartItem.cart_id == cart.id).order_by(CartItem.id)))


def _touch(cart: Cart) -> None:
    cart.version += 1
    cart.updated_at = func.now()


def _terms(profile: Profile, cart: Cart) -> list[str]:
    return allergen_rules.normalise(list(profile.allergens) + list(cart.extra_allergens))


# --- refusals --------------------------------------------------------------------

def _refusal(code: str, dish: Dish, r: Restaurant, profile: Profile, reason: str) -> AppError:
    pick = "Pick a dish marked OK for you on the menu."
    if code == "OUT_OF_CITY":
        return AppError(code, f"{dish.name} is from {r.name} in {r.city}, but you get deliveries in {profile.city}.",
                        f"Pick a restaurant in {profile.city}.", status=422)
    if code == "RESTAURANT_CLOSED":
        return AppError(code, f"{r.name} is closed right now, so {dish.name} can't be added.",
                        "Pick an open restaurant.", status=409)
    if code == "DIET_NOT_ALLOWED":
        return AppError(code, f"{dish.name} doesn't fit your {profile.diet} diet: {reason}.", pick, status=422)
    if code == "ALLERGENS_UNKNOWN":
        return AppError(code, f"We don't know the allergens in {dish.name}, and you have allergens to avoid.",
                        pick, status=422)
    return AppError(code, f"{dish.name} {reason}, which you avoid.", pick, status=422)


def _refuse(db: Db, allergens_changed: bool, error: AppError):
    """Refuse the dish, but keep newly stated allergens: they are about the user, not the dish."""
    if allergens_changed:
        db.commit()
    raise error


# --- changing the cart -----------------------------------------------------------

def add_extra_allergens(db: Db, profile: Profile, terms: list[str]) -> list[str]:
    """Allergens the user stated in chat (guardrails/requests.stated_allergens): they only add to the
    cart's extra_allergens, which clear when the order is placed or the cart is emptied."""
    cart = lock_cart(db, profile.user_id)
    merged = allergen_rules.normalise(list(cart.extra_allergens) + list(terms))
    if merged != list(cart.extra_allergens):
        cart.extra_allergens = merged
        _touch(cart)
        db.flush()
    return merged


def change_item(db: Db, profile: Profile, change: CartChange) -> dict:
    """Add a dish, change its quantity or remove it (quantity 0). Returns the cart."""
    extra = check_change(change)
    cart = lock_cart(db, profile.user_id)

    merged = allergen_rules.normalise(list(cart.extra_allergens) + extra)
    allergens_changed = merged != list(cart.extra_allergens)
    if allergens_changed:
        cart.extra_allergens = merged
        _touch(cart)

    dish = db.get(Dish, change.dish_id.strip())
    if dish is None:
        _refuse(db, allergens_changed, AppError("DISH_NOT_FOUND", "That dish doesn't exist.",
                                                "Use a dish id from a menu or search result.", status=404))
    r = db.get(Restaurant, dish.restaurant_id)

    items = _items(db, cart)
    existing = next((i for i in items if i.dish_id == dish.id), None)
    current = existing.quantity if existing else 0
    if change.quantity == 0:
        new = 0
    else:
        new = current + change.quantity if change.mode == "add" else change.quantity

    if new > MAX_QUANTITY:
        _refuse(db, allergens_changed, AppError(
            "QUANTITY_LIMIT",
            f"You can have at most {MAX_QUANTITY} of one dish" + (f"; you already have {current}." if current else "."),
            f"Choose {MAX_QUANTITY - current if change.mode == 'add' else MAX_QUANTITY} or fewer.", status=422))

    if new == current:
        if allergens_changed:
            db.flush()
        return view(db, profile, cart)

    if new > current:
        # Adding: every safety check, before anything in the cart changes.
        problems = catalogue.dish_problems(dish, r, profile, _terms(profile, cart))
        if problems:
            code, reason = problems[0]
            _refuse(db, allergens_changed, _refusal(code, dish, r, profile, reason))
        if items and cart.restaurant_id != r.id:
            if not change.replace_cart:
                old = db.get(Restaurant, cart.restaurant_id)
                _refuse(db, allergens_changed, AppError(
                    "RESTAURANT_CONFLICT",
                    f"Your cart has dishes from {old.name}. {dish.name} is from {r.name}, "
                    "and a cart can only have one restaurant.",
                    f"Empty the cart first, or add again with replace_cart true to start a new cart from {r.name}.",
                    status=409))
            db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
            existing = None
            new = change.quantity

    # Apply. Removing or lowering reaches here with no safety checks, on purpose.
    if new == 0:
        db.delete(existing)
    elif existing:
        existing.quantity = new
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=new))
    db.flush()
    has_items = db.scalar(select(func.count()).select_from(CartItem).where(CartItem.cart_id == cart.id)) > 0
    cart.restaurant_id = r.id if has_items else None  # removing the last dish frees the restaurant
    if not allergens_changed:
        _touch(cart)
    db.flush()
    return view(db, profile, cart)


def clean_notes(notes) -> str:
    """Notes for the restaurant: control characters become spaces, then trimmed; at most 200 characters."""
    if not isinstance(notes, str):
        raise _invalid("INVALID_NOTES", "Notes must be text.", "Send the notes as text.")
    cleaned = " ".join(_CONTROL.sub(" ", notes).split())
    if len(cleaned) > MAX_NOTES_LENGTH:
        raise _invalid("NOTES_TOO_LONG", f"Notes can be at most {MAX_NOTES_LENGTH} characters.",
                       "Shorten the notes and try again.")
    return cleaned


def set_extras(db: Db, profile: Profile, cutlery=None, notes=None) -> dict:
    """Cutlery and notes from the cart page. Only what was sent changes. Returns the cart with them."""
    if cutlery is not None and not isinstance(cutlery, bool):
        raise _invalid("INVALID_CUTLERY", "Cutlery must be true or false.", "Send true or false.")
    cleaned = clean_notes(notes) if notes is not None else None
    cart = lock_cart(db, profile.user_id)
    changed = False
    if cutlery is not None and cart.cutlery != cutlery:
        cart.cutlery, changed = cutlery, True
    if cleaned is not None and cart.notes != cleaned:
        cart.notes, changed = cleaned, True
    if changed:
        _touch(cart)
        db.flush()
    return page_view(db, profile, cart)


def reset(db: Db, cart: Cart) -> bool:
    """Clears items, restaurant, extra allergens, max_total, cutlery and notes. Used by "Empty cart" and,
    in step 6, by placing an order. Returns whether anything changed."""
    had_items = db.execute(delete(CartItem).where(CartItem.cart_id == cart.id)).rowcount > 0
    changed = (had_items or cart.restaurant_id is not None or bool(cart.extra_allergens)
               or cart.max_total is not None or cart.cutlery or cart.notes != "")
    if changed:
        cart.restaurant_id = None
        cart.extra_allergens = []
        cart.max_total = None
        cart.cutlery = False
        cart.notes = ""
        _touch(cart)
        db.flush()
    return changed


def empty(db: Db, profile: Profile) -> dict:
    cart = lock_cart(db, profile.user_id)
    reset(db, cart)
    return view(db, profile, cart)


def _load(db: Db, profile: Profile) -> Cart:
    db.execute(insert(Cart).values(user_id=profile.user_id).on_conflict_do_nothing(index_elements=["user_id"]))
    return db.scalars(select(Cart).where(Cart.user_id == profile.user_id)).one()


def get(db: Db, profile: Profile) -> dict:
    return view(db, profile, _load(db, profile))


# --- the cart page (REST only) ---------------------------------------------------

def page_view(db: Db, profile: Profile, cart: Cart | None = None) -> dict:
    """view() plus cutlery and notes, for the cart page only. Genie and the MCP tools use view()."""
    cart = cart if cart is not None else _load(db, profile)
    return {**view(db, profile, cart), "cutlery": cart.cutlery, "notes": cart.notes}


def change_item_for_page(db: Db, profile: Profile, change: CartChange) -> dict:
    change_item(db, profile, change)
    return page_view(db, profile)


def empty_for_page(db: Db, profile: Profile) -> dict:
    empty(db, profile)
    return page_view(db, profile)


# --- showing the cart ------------------------------------------------------------

def view(db: Db, profile: Profile, cart: Cart) -> dict:
    """The cart with live prices. Every dish is checked again, so a profile change or a
    closed restaurant shows up as a warning here and blocks ordering in step 6."""
    terms = _terms(profile, cart)
    rows = db.execute(select(CartItem, Dish).join(Dish, CartItem.dish_id == Dish.id)
                      .where(CartItem.cart_id == cart.id).order_by(CartItem.id)).all()
    r = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    items, warnings = [], []
    if r is not None:
        if r.city != profile.city:
            warnings.append(f"{r.name} is in {r.city}, outside your delivery city ({profile.city}).")
        if not r.is_open:
            warnings.append(f"{r.name} is closed right now, so this cart can't be ordered.")
    for item, dish in rows:
        problems = catalogue.dish_problems(dish, r, profile, terms)
        dish_only = [reason for code, reason in problems if code not in ("OUT_OF_CITY", "RESTAURANT_CLOSED")]
        if dish_only:
            warnings.append(f"{dish.name}: {'; '.join(dish_only)}. Remove it before ordering.")
        items.append({
            "dish_id": dish.id, "name": dish.name, "price": dish.price, "quantity": item.quantity,
            "line_total": dish.price * item.quantity, "veg_type": dish.veg_type,
            "allergens": catalogue.dish_allergens(dish), "prep_minutes": dish.prep_minutes,
            "allowed": not problems, "blocked_reason": "; ".join(reason for _, reason in problems) or None,
        })
    total = sum(i["line_total"] for i in items)
    eta_minutes = None
    if items:
        longest = max(i["prep_minutes"] for i in items)
        eta_minutes = eta.eta_minutes(longest, r.lat, r.lng, profile.lat, profile.lng)
    if items and profile.default_budget is not None and total > profile.default_budget:
        warnings.append(f"Total ₹{total} is over your ₹{profile.default_budget} budget.")
    if items and cart.max_total is not None and total > cart.max_total:
        warnings.append(f"Total ₹{total} is over your ₹{cart.max_total} limit for this order.")
    return {
        "restaurant": catalogue.restaurant_view(r, profile) if r else None,
        "items": items,
        "item_count": sum(i["quantity"] for i in items),
        "total": total,
        "eta_minutes": eta_minutes,
        "extra_allergens": list(cart.extra_allergens),
        "max_total": cart.max_total,
        "version": cart.version,
        "warnings": warnings,
        "can_order": bool(items) and all(i["allowed"] for i in items),
    }
