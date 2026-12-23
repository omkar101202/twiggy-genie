"""Suggestions from the user's past orders: "Order again" chips, "same as last time", and the past orders
Genie sees as data.

- Cancelled orders are never used.
- Every dish is checked again for the user now, with the same check as menus and the cart
  (catalogue.dish_cards): diet, allergens (profile and chat-stated), open restaurant, delivery city.
- Prices are always today's: a past price is only shown next to today's when it changed.
- Only the user's own orders are read (every query filters on user_id).
"""
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session as Db

from app.core.errors import AppError
from app.db.models import Order, OrderItem, Restaurant
from app.services import catalogue, profiles
from app.services import cart as carts

MAX_CHIPS = 3
CONTEXT_ORDERS = 3
CONTEXT_NAME_CHARS = 40


def _extra_allergens(db: Db, profile) -> list[str]:
    return carts.get(db, profile)["extra_allergens"]


def past_order_dishes(db: Db, user_id: UUID) -> list[dict]:
    """Up to MAX_CHIPS dishes from the user's past orders that they can order now: most-ordered first
    (in how many orders), then the most recent. Each is a dish card plus "times_ordered"."""
    profile = profiles.get_profile(db, user_id)
    rows = db.execute(
        select(OrderItem.dish_id, func.count(func.distinct(Order.id)).label("times"),
               func.max(Order.placed_at).label("last"))
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user_id, Order.cancelled_at.is_(None))
        .group_by(OrderItem.dish_id)
        .order_by(func.count(func.distinct(Order.id)).desc(), func.max(Order.placed_at).desc(), OrderItem.dish_id)
    ).all()
    times = {r.dish_id: r.times for r in rows}
    cards = catalogue.dish_cards(db, profile, [r.dish_id for r in rows], _extra_allergens(db, profile))
    return [{**c, "times_ordered": times[c["id"]]} for c in cards if c["allowed"]][:MAX_CHIPS]


def _plan(db: Db, profile, order: Order, extra: list[str]) -> dict:
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)).all()
    cards = {c["id"]: c for c in catalogue.dish_cards(db, profile, [i.dish_id for i in items], extra)}
    r = db.get(Restaurant, order.restaurant_id)
    return {
        "order_id": str(order.id), "placed_at": order.placed_at.isoformat(),
        "restaurant": {"id": r.id, "name": r.name},
        "items": [{"dish_id": i.dish_id, "name": i.name, "quantity": i.quantity, "paid": i.price,
                   "price": cards[i.dish_id]["price"] if i.dish_id in cards else None,
                   "ok": bool(cards.get(i.dish_id, {}).get("allowed")),
                   "reason": None if cards.get(i.dish_id, {}).get("allowed")
                   else (cards.get(i.dish_id, {}).get("blocked_reason") or "it is no longer on the menu")}
                  for i in items],
    }


def repeat_plan(db: Db, user_id: UUID) -> dict | None:
    """The user's latest order that wasn't cancelled, with each dish marked as orderable now ("ok") or
    not ("reason"), and today's price next to what they paid. None if there is no such order."""
    profile = profiles.get_profile(db, user_id)
    order = db.scalars(select(Order).where(Order.user_id == user_id, Order.cancelled_at.is_(None))
                       .order_by(Order.placed_at.desc(), Order.id).limit(1)).first()
    return _plan(db, profile, order, _extra_allergens(db, profile)) if order else None


def reorder_dish(db: Db, user_id: UUID, dish_id) -> dict:
    """An "Order again" chip: the dish must be in one of the user's orders that wasn't cancelled.
    Returns {dish_id, name, restaurant, paid} (what they paid the last time)."""
    if not isinstance(dish_id, str):
        raise _not_in_past_orders()
    row = db.execute(
        select(OrderItem.name, OrderItem.price, Restaurant.name.label("restaurant"))
        .join(Order, Order.id == OrderItem.order_id).join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(Order.user_id == user_id, Order.cancelled_at.is_(None), OrderItem.dish_id == dish_id)
        .order_by(Order.placed_at.desc()).limit(1)).first()
    if row is None:
        raise _not_in_past_orders()
    return {"dish_id": dish_id, "name": row.name, "restaurant": row.restaurant, "paid": row.price}


def _not_in_past_orders() -> AppError:
    return AppError("NOT_IN_PAST_ORDERS", "That dish isn't in your past orders.",
                    "Pick one of the Order again suggestions, or ask Genie for it.", status=404)


def _short(name: str) -> str:
    return name if len(name) <= CONTEXT_NAME_CHARS else name[:CONTEXT_NAME_CHARS - 1] + "…"


def _day(placed_at: str) -> str:
    return datetime.fromisoformat(placed_at).strftime("%d %b")


def context_text(db: Db, user_id: UUID) -> str:
    """The user's last orders that weren't cancelled, for Genie's context, built from structured fields
    only: date, restaurant, quantity, dish name (cut short) and id, and whether it can be ordered now."""
    profile = profiles.get_profile(db, user_id)
    extra = _extra_allergens(db, profile)
    orders = db.scalars(select(Order).where(Order.user_id == user_id, Order.cancelled_at.is_(None))
                        .order_by(Order.placed_at.desc(), Order.id).limit(CONTEXT_ORDERS)).all()
    if not orders:
        return "none"
    parts = []
    for o in orders:
        p = _plan(db, profile, o, extra)
        dishes = ", ".join(
            f"{i['quantity']} x {_short(i['name'])} ({i['dish_id']}, "
            f"{'can order' if i['ok'] else 'cannot order now: ' + i['reason']})" for i in p["items"])
        parts.append(f"{_day(p['placed_at'])}, {_short(p['restaurant']['name'])} ({p['restaurant']['id']}): {dishes}")
    return "; ".join(parts)


def past_dish_ids(db: Db, user_id: UUID) -> set[str]:
    """Dish ids in the user's last CONTEXT_ORDERS orders that weren't cancelled (Genie may name these)."""
    recent = (select(Order.id).where(Order.user_id == user_id, Order.cancelled_at.is_(None))
              .order_by(Order.placed_at.desc(), Order.id).limit(CONTEXT_ORDERS))
    return set(db.scalars(select(OrderItem.dish_id).where(OrderItem.order_id.in_(recent))).all())
