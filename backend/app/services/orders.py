"""Preview and place orders. Nothing is ordered unless the user saw this exact cart and said yes.

- preview() rechecks every rule, then stores a random confirmation id tied to the user, a hash of
  the cart (restaurant, items, quantities, prices, address, coordinates, max_total, extra
  allergens) and the total. It is valid for 10 minutes (database time) and single use.
- place() consumes the id and creates the order in one transaction. A fake id and another user's
  id give the same CONFIRMATION_NOT_FOUND, so an id's existence is never revealed.
- Above Rs 2,000 the first place() creates no order: it returns RECONFIRMATION_REQUIRED and a new
  preview of the same cart gives a level-2 id (parent_id set), the only kind that can place it.
- The server calculates every price and total; requests never send them.
- Confirmation ids never appear in logs or error messages.
- Reading and cancelling orders use order_status.status_of(), the single lifecycle rule.
"""
import hashlib
import json
import secrets
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as Db

from app.core.errors import AppError
from app.db.models import CartItem, Confirmation, Dish, Order, OrderItem, Profile, Restaurant
from app.services import cart as carts
from app.services import catalogue, order_status
from app.services.geo import distance_km

VALID_MINUTES = 10
RECONFIRM_ABOVE = 2000
MAX_TOTAL_LIMIT = 1_000_000
ID_PREFIX = "cf_"
MAX_ID_LENGTH = 100
_VALID_FOR = text(f"now() + interval '{VALID_MINUTES} minutes'")

UNSET = object()  # "max_total not sent", which keeps the current one


# --- checks ----------------------------------------------------------------------

def check_max_total(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_TOTAL_LIMIT:
        raise AppError("INVALID_MAX_TOTAL", f"The spending limit must be a whole number of rupees, 1 to {MAX_TOTAL_LIMIT:,}.",
                       "Send a whole number, or leave it out to keep the current limit.", status=422)
    return value


def _not_found() -> AppError:
    # Same answer for a fake id and another user's id. Never repeats the id.
    return AppError("CONFIRMATION_NOT_FOUND", "That confirmation doesn't exist.",
                    "Call preview again to get a new confirmation id.", status=404)


def cart_hash(db: Db, profile: Profile, cart) -> str:
    """Fingerprint of everything the user saw. Any change makes the old confirmation stale."""
    rows = db.execute(select(CartItem.dish_id, CartItem.quantity, Dish.price)
                      .join(Dish, CartItem.dish_id == Dish.id)
                      .where(CartItem.cart_id == cart.id).order_by(CartItem.dish_id)).all()
    payload = {
        "cart": cart.id, "restaurant": cart.restaurant_id,
        "items": [[d, q, p] for d, q, p in rows],
        "address": profile.address, "city": profile.city, "lat": f"{float(profile.lat):.5f}", "lng": f"{float(profile.lng):.5f}",
        "max_total": cart.max_total, "extra_allergens": sorted(cart.extra_allergens),
        "cutlery": cart.cutlery, "notes": cart.notes,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _check_orderable(db: Db, profile: Profile, cart, view: dict) -> None:
    """Every safety rule, again: diet, allergens (profile + extra), open, same city."""
    if not view["items"]:
        raise AppError("EMPTY_CART", "Your cart is empty.", "Add a dish first.", status=422)
    terms = carts._terms(profile, cart)
    r = db.get(Restaurant, cart.restaurant_id)
    for item in view["items"]:
        dish = db.get(Dish, item["dish_id"])
        problems = catalogue.dish_problems(dish, r, profile, terms)
        if problems:
            code, reason = problems[0]
            err = carts._refusal(code, dish, r, profile, reason)
            err.next_step = "Remove that dish from the cart, then preview again." \
                if code not in ("RESTAURANT_CLOSED", "OUT_OF_CITY") else "Empty the cart and pick an open restaurant in your city."
            raise err


def _save_then_raise(db: Db, changed: bool, error: AppError):
    if changed:
        db.commit()
    raise error


# --- preview ---------------------------------------------------------------------

def preview(db: Db, profile: Profile, max_total=UNSET) -> dict:
    cart = carts.lock_cart(db, profile.user_id)
    changed = False
    if max_total is not UNSET and max_total is not None:
        max_total = check_max_total(max_total)
        if cart.max_total != max_total:
            cart.max_total = max_total  # a new limit replaces the old one
            carts._touch(cart)
            changed = True
            db.flush()

    view = carts.view(db, profile, cart)
    try:
        _check_orderable(db, profile, cart, view)
    except AppError as e:
        _save_then_raise(db, changed, e)
    total = view["total"]
    if cart.max_total is not None and total > cart.max_total:
        _save_then_raise(db, changed, AppError(
            "MAX_TOTAL_EXCEEDED", f"The total is ₹{total}, above your ₹{cart.max_total} limit.",
            "Remove or reduce dishes, or set a higher limit, then preview again.", status=422))

    digest = cart_hash(db, profile, cart)
    parent = None
    if total > RECONFIRM_ABOVE:
        # A level-1 id for this same cart that was answered with RECONFIRMATION_REQUIRED recently.
        parent = db.scalars(
            select(Confirmation).where(
                Confirmation.user_id == profile.user_id, Confirmation.cart_id == cart.id,
                Confirmation.cart_hash == digest, Confirmation.level == 1,
                Confirmation.reconfirm_requested_at.is_not(None),
                Confirmation.reconfirm_requested_at > text(f"now() - interval '{VALID_MINUTES} minutes'"))
            .order_by(Confirmation.reconfirm_requested_at.desc()).limit(1)).first()

    conf = Confirmation(
        id=ID_PREFIX + secrets.token_urlsafe(24), user_id=profile.user_id, cart_id=cart.id, cart_hash=digest,
        total=total, level=2 if parent else 1, parent_id=parent.id if parent else None, expires_at=_VALID_FOR)
    db.add(conf)
    db.flush()
    db.refresh(conf, ["expires_at"])

    return {
        "confirmation_id": conf.id,
        "level": conf.level,
        "expires_at": conf.expires_at.isoformat(),
        "valid_minutes": VALID_MINUTES,
        "needs_reconfirmation": total > RECONFIRM_ABOVE and conf.level == 1,
        "restaurant": view["restaurant"],
        "items": [{k: i[k] for k in ("dish_id", "name", "price", "quantity", "line_total")} for i in view["items"]],
        "total": total,
        "eta_minutes": view["eta_minutes"],
        "address": profile.address,
        "city": profile.city,
        "max_total": cart.max_total,
        "extra_allergens": view["extra_allergens"],
        "warnings": view["warnings"],
        # For the cart page's bill only; the MCP preview_order tool leaves both out.
        "cutlery": cart.cutlery,
        "notes": cart.notes,
    }


# --- place -----------------------------------------------------------------------

def place(db: Db, profile: Profile, confirmation_id) -> dict:
    if not isinstance(confirmation_id, str) or not confirmation_id or len(confirmation_id) > MAX_ID_LENGTH:
        raise _not_found()
    # Always filtered on the logged-in user. Locked, so two clicks can't both use it.
    conf = db.scalars(select(Confirmation).where(Confirmation.id == confirmation_id,
                                                 Confirmation.user_id == profile.user_id)
                      .with_for_update()).first()
    if conf is None:
        raise _not_found()
    if conf.consumed_at is not None:
        raise AppError("CONFIRMATION_USED", "That confirmation was already used.",
                       "Check your orders; if you still want to order, preview again.", status=409)
    if db.scalar(select(Confirmation.expires_at <= func.now()).where(Confirmation.id == conf.id)):
        raise AppError("CONFIRMATION_EXPIRED", f"That confirmation is older than {VALID_MINUTES} minutes.",
                       "Call preview again to get a new confirmation id.", status=410)

    cart = carts.lock_cart(db, profile.user_id)
    if cart.id != conf.cart_id or cart_hash(db, profile, cart) != conf.cart_hash:
        raise AppError("CONFIRMATION_STALE",
                       "The cart, address, spending limit or notes changed after the preview.",
                       "Call preview again and show the user the new total.", status=409)
    view = carts.view(db, profile, cart)
    _check_orderable(db, profile, cart, view)

    if conf.level == 1 and conf.total > RECONFIRM_ABOVE:
        conf.reconfirm_requested_at = func.now()
        conf.consumed_at = func.now()
        db.commit()
        raise AppError("RECONFIRMATION_REQUIRED", f"This order is ₹{conf.total}, above ₹2,000.",
                       "Show the user the total, ask again, then call preview again for a new id.", status=409)

    # The hash matched, so the cart, prices, address and coordinates are exactly those shown at preview.
    order = Order(user_id=profile.user_id, restaurant_id=cart.restaurant_id, confirmation_id=conf.id,
                  total=view["total"], address=profile.address, city=profile.city, lat=profile.lat,
                  lng=profile.lng, eta_minutes=view["eta_minutes"], cutlery=cart.cutlery, notes=cart.notes)
    db.add(order)
    db.flush()
    for i in view["items"]:
        db.add(OrderItem(order_id=order.id, dish_id=i["dish_id"], name=i["name"], price=i["price"],
                         quantity=i["quantity"]))
    conf.consumed_at = func.now()
    carts.reset(db, cart)  # empties the cart and clears extra allergens and max_total
    db.flush()
    return get_order(db, profile.user_id, order.id)


# --- reading orders ---------------------------------------------------------------

def _order_not_found() -> AppError:
    return AppError("ORDER_NOT_FOUND", "That order doesn't exist.", "Check your list of orders.", status=404)


def _db_now(db: Db):
    return db.scalar(select(func.now()))


def _order_view(db: Db, order: Order, now) -> dict:
    r = db.get(Restaurant, order.restaurant_id)
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)).all()
    return {
        **order_status.status_of(order.placed_at, order.eta_minutes, order.cancelled_at, now),
        "id": str(order.id),
        "restaurant": {"id": r.id, "name": r.name, "cuisine": r.cuisine},
        "items": [{"dish_id": i.dish_id, "name": i.name, "price": i.price, "quantity": i.quantity,
                   "line_total": i.price * i.quantity} for i in items],
        "total": order.total,
        "address": order.address,
        "city": order.city,
        "eta_minutes": order.eta_minutes,
        "placed_at": order.placed_at.isoformat(),
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        "map": _map_of(r, order),
        # For the order page only; the MCP tools leave both out.
        "cutlery": order.cutlery,
        "notes": order.notes,
    }


def _map_of(r: Restaurant, order: Order) -> dict:
    """Both ends of the delivery, for the order page's drawn map. MCP tools don't pass it on."""
    start, end = (float(r.lat), float(r.lng)), (float(order.lat), float(order.lng))
    return {"restaurant": {"lat": start[0], "lng": start[1]}, "delivery": {"lat": end[0], "lng": end[1]},
            "distance_km": round(distance_km(*start, *end), 1)}


def _find_order(db: Db, user_id, order_id, lock: bool = False) -> Order:
    """Always filtered on the user: another user's order is simply "not found"."""
    try:
        oid = order_id if isinstance(order_id, UUID) else UUID(str(order_id))
    except ValueError:
        raise _order_not_found() from None
    query = select(Order).where(Order.id == oid, Order.user_id == user_id)
    order = db.scalars(query.with_for_update() if lock else query).first()
    if order is None:
        raise _order_not_found()
    db.refresh(order, ["placed_at", "cancelled_at"])
    return order


def get_order(db: Db, user_id, order_id) -> dict:
    """The order with its live status. Used by GET /api/orders/:id and the MCP track_order tool."""
    return _order_view(db, _find_order(db, user_id, order_id), _db_now(db))


def live_order(db: Db, user_id, order_id) -> dict:
    """The order as get_order gives it, plus "next_change_in": seconds until its next stage (None when
    finished). Used by the live stream, GET /api/orders/:id/stream."""
    order, now = _find_order(db, user_id, order_id), _db_now(db)
    return {**_order_view(db, order, now), "next_change_in": order_status.seconds_to_next_change(
        order.placed_at, order.eta_minutes, order.cancelled_at, now)}


def latest_order(db: Db, user_id) -> dict:
    """track_order without an order id: the user's newest order."""
    order = db.scalars(select(Order).where(Order.user_id == user_id)
                       .order_by(Order.placed_at.desc(), Order.id).limit(1)).first()
    if order is None:
        raise AppError("ORDER_NOT_FOUND", "You haven't placed any orders yet.", "Place an order first.", status=404)
    return _order_view(db, order, _db_now(db))


def list_orders(db: Db, user_id, limit: int = 20) -> list[dict]:
    orders = db.scalars(select(Order).where(Order.user_id == user_id)
                        .order_by(Order.placed_at.desc(), Order.id).limit(limit)).all()
    now = _db_now(db)
    return [_order_view(db, o, now) for o in orders]


def cancel(db: Db, user_id, order_id) -> dict:
    """Cancel in PLACED or ACCEPTED only. The row is locked, so two cancels can't both go through.
    Used by POST /api/orders/:id/cancel and the MCP cancel_order tool."""
    order = _find_order(db, user_id, order_id, lock=True)
    current = order_status.status_of(order.placed_at, order.eta_minutes, order.cancelled_at, _db_now(db))
    if current["status"] == order_status.CANCELLED:
        raise AppError("ORDER_ALREADY_CANCELLED", "This order was already cancelled.",
                       "Nothing more to do; place a new order if you still want food.", status=409)
    if not current["can_cancel"]:
        raise AppError("CANCEL_NOT_ALLOWED",
                       f"This order is {current['status']}, so it can't be cancelled.",
                       "Orders can be cancelled only while PLACED or ACCEPTED.", status=409)
    order.cancelled_at = func.now()
    db.flush()
    return get_order(db, user_id, order.id)
