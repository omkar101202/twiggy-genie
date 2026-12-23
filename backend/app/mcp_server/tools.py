"""The eight MCP tools. Each one checks its input, calls the same service the website uses, and formats
the answer: structured data plus a short summary. No business or safety rule lives here.

Text in results is built from structured fields only; restaurant descriptions are never returned.
"""
import logging
from typing import Annotated, Literal

from fastapi import FastAPI
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult, ToolAnnotations
from pydantic import Field

from app.core.errors import AppError
from app.mcp_server import results, schemas
from app.mcp_server.auth import USER_KEY
from app.mcp_server.db import session
from app.services import cart as carts
from app.services import catalogue, orders, profiles

log = logging.getLogger("twiggy.mcp")

SEARCH_DEFAULT_RESTAURANTS, SEARCH_MAX_RESTAURANTS = 5, 10
SEARCH_DEFAULT_DISHES, SEARCH_MAX_DISHES = 3, 5
TOOL_NAMES = ("search_restaurants", "get_menu", "add_to_cart", "view_cart",
              "preview_order", "place_order", "track_order", "cancel_order")

READ = dict(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
WRITE = dict(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
DESTRUCTIVE = dict(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)

Allergens = Annotated[list[str] | None, Field(
    description="Allergens the user mentioned now, e.g. [\"peanut\"]. They only add to the profile's, never remove.",
    max_length=20)]


# --- formatting (structured fields only) ------------------------------------------------------------

def _dish(d: dict) -> dict:
    return {k: d[k] for k in ("id", "name", "price", "veg_type", "jain_friendly", "spice_level", "allergens",
                              "rating", "eta_minutes", "allowed", "blocked_reason")}


def _line(i: dict) -> dict:
    return {k: i[k] for k in ("dish_id", "name", "price", "quantity", "line_total")}


def _cart(c: dict) -> dict:
    r = c["restaurant"]
    return {
        "restaurant": {"id": r["id"], "name": r["name"], "is_open": r["is_open"]} if r else None,
        "items": [{**_line(i), "allowed": i["allowed"], "blocked_reason": i["blocked_reason"]} for i in c["items"]],
        **{k: c[k] for k in ("item_count", "total", "eta_minutes", "extra_allergens", "max_total", "warnings",
                             "can_order")},
    }


def _order(o: dict) -> dict:
    return {
        **{k: o[k] for k in ("id", "status", "can_cancel", "minutes_left", "eta_minutes", "delivery_minutes",
                             "demo_mode", "total", "address", "city", "placed_at", "cancelled_at", "timeline")},
        "restaurant": {"id": o["restaurant"]["id"], "name": o["restaurant"]["name"]},
        "items": [_line(i) for i in o["items"]],
    }


def _cart_summary(c: dict) -> str:
    if not c["items"]:
        return "The cart is empty."
    lines = ", ".join(f"{i['quantity']} x {i['name']} ({i['dish_id']}, ₹{i['price']})" for i in c["items"])
    text = f"Cart from {c['restaurant']['name']}: {lines}. Total ₹{c['total']}, about {c['eta_minutes']} min."
    if c["warnings"]:
        text += " Warnings: " + " ".join(c["warnings"])
    return text


def _order_summary(o: dict) -> str:
    if o["status"] == "CANCELLED":
        return f"Order {o['id']} from {o['restaurant']['name']} (₹{o['total']}) is CANCELLED."
    text = f"Order {o['id']} from {o['restaurant']['name']} (₹{o['total']}) is {o['status']}"
    if o["status"] != "DELIVERED":
        text += f", about {o['minutes_left']} min left"
    if o["can_cancel"]:
        text += "; it can still be cancelled"
    return text + "."


def register(mcp: MCPServer, app: FastAPI) -> None:
    """Adds the eight tools to `mcp`. Database work goes through the app's get_db."""

    def run(ctx: Context, work) -> CallToolResult:
        """Find the token's user and profile, do the work in one transaction, turn refusals into results."""
        user_id = ctx.request_context.request.scope.get(USER_KEY) if ctx.request_context.request else None
        if user_id is None:
            return results.refused(AppError("NOT_AUTHENTICATED", "No valid access token.", "Send a bearer token."))
        try:
            with session(app) as db:
                return work(db, profiles.get_profile(db, user_id))
        except AppError as e:
            return results.refused(e)
        except Exception as e:  # never show details; the log gets only the error type
            log.error("MCP tool failed: %s", type(e).__name__)
            return results.internal_error()

    @mcp.tool(
        title="Search restaurants",
        description=(
            "Find open restaurants in the user's delivery city with dishes this user can order (diet and allergens "
            "are applied automatically). Prices are rupees, times are minutes, spice is 0-5 (spicy = 4-5, medium "
            "= 2-3). Returns up to `limit` restaurants with their best `dishes_per_restaurant` dishes."),
        annotations=ToolAnnotations(title="Search restaurants", **READ))
    def search_restaurants(
        ctx: Context,
        query: Annotated[str | None, Field(description="Dish, cuisine or restaurant words, e.g. \"paneer\"",
                                           max_length=100)] = None,
        cuisine: Annotated[str | None, Field(description="e.g. North Indian, Chinese, Biryani", max_length=100)] = None,
        veg_only: Annotated[bool, Field(description="Only veg dishes")] = False,
        max_price: Annotated[int | None, Field(description="Highest dish price in rupees", ge=1)] = None,
        min_rating: Annotated[float | None, Field(description="Lowest restaurant rating, 0-5", ge=0, le=5)] = None,
        max_eta_minutes: Annotated[int | None, Field(description="Longest delivery time in minutes", ge=1)] = None,
        min_spice: Annotated[int | None, Field(description="Lowest spice level, 0-5", ge=0, le=5)] = None,
        max_spice: Annotated[int | None, Field(description="Highest spice level, 0-5", ge=0, le=5)] = None,
        exclude_allergens: Allergens = None,
        limit: Annotated[int, Field(description="How many restaurants", ge=1, le=SEARCH_MAX_RESTAURANTS)]
        = SEARCH_DEFAULT_RESTAURANTS,
        dishes_per_restaurant: Annotated[int, Field(description="How many dishes per restaurant", ge=1,
                                                    le=SEARCH_MAX_DISHES)] = SEARCH_DEFAULT_DISHES,
    ) -> Annotated[CallToolResult, schemas.SearchResult]:
        def work(db, profile):
            extra = carts.get(db, profile)["extra_allergens"] + list(exclude_allergens or [])
            found = catalogue.search(db, profile, catalogue.SearchFilters(
                query=query, cuisine=cuisine, veg_only=veg_only, max_price=max_price, min_rating=min_rating,
                max_eta_minutes=max_eta_minutes, min_spice=min_spice, max_spice=max_spice, exclude_allergens=extra,
                limit=limit, dishes_per_restaurant=dishes_per_restaurant))
            data = {
                "city": found["city"],
                "restaurants": [{**{k: r[k] for k in ("id", "name", "cuisine", "rating", "is_open", "distance_km",
                                                      "eta_minutes", "matching_dishes")},
                                 "dishes": [_dish(d) for d in r["dishes"]]} for r in found["results"]],
                "closed_matches": [{"id": c["id"], "name": c["name"], "matching_dishes": c["matching_dishes"]}
                                   for c in found["closed_matches"][:3]],
                "explanation": found["explanation"],
                "used_as_filters": found["used_as_filters"],
                "cuisine_searched_as_text": found["cuisine_searched_as_text"],
                "word_hint": found["word_hint"],
            }
            note = (f"Used as filters, not searched as text: {', '.join(found['used_as_filters'])}. "
                    if found["used_as_filters"] else "")
            if found["cuisine_searched_as_text"]:
                note += (f'No {found["city"]} restaurant has {found["cuisine_searched_as_text"]} cuisine, so it was '
                         "looked for in dish names instead. ")
            if not data["restaurants"]:
                hint = found["word_hint"]
                again = (f" No dish has all those words. Search again with one of these words alone: "
                         f"{', '.join(hint['search_again_with'])}. A user who named a dish still has to agree "
                         "to a different one." if hint else "")
                return results.ok(data, note + (found["explanation"] or f"Nothing found in {found['city']}.") + again)
            parts = [f"{r['name']} ({r['id']}, {r['cuisine']}, {r['rating']}★): " + ", ".join(
                f"{d['name']} ({d['id']}, ₹{d['price']}, spice {d['spice_level']}, {d['eta_minutes']} min)"
                for d in r["dishes"]) for r in data["restaurants"]]
            return results.ok(data, f"{note}{len(parts)} restaurants in {found['city']}. " + " | ".join(parts))
        return run(ctx, work)

    @mcp.tool(
        title="Get menu",
        description=("Every dish of one restaurant, each marked allowed or not for this user, with the reason. "
                     "Prices are rupees, times are minutes. Use a restaurant id from search_restaurants."),
        annotations=ToolAnnotations(title="Get menu", **READ))
    def get_menu(
        ctx: Context,
        restaurant_id: Annotated[str, Field(description="e.g. R001", min_length=1, max_length=20)],
        exclude_allergens: Allergens = None,
    ) -> Annotated[CallToolResult, schemas.MenuResult]:
        def work(db, profile):
            extra = carts.get(db, profile)["extra_allergens"] + list(exclude_allergens or [])
            m = catalogue.get_menu(db, profile, restaurant_id, extra)
            data = {
                "restaurant": {k: m[k] for k in ("id", "name", "city", "cuisine", "rating", "is_open", "open_hours",
                                                 "distance_km")},
                "outside_city": m["outside_city"],
                "dishes": [_dish(d) for d in m["dishes"]],
            }
            allowed = [d for d in data["dishes"] if d["allowed"]]
            text = f"{m['name']} ({m['id']}, {m['city']}): {len(allowed)} of {len(data['dishes'])} dishes allowed."
            if not m["is_open"]:
                text += " It is closed, so nothing can be ordered now."
            if m["outside_city"]:
                text += " It is outside the user's delivery city."
            if allowed:
                text += " Allowed: " + ", ".join(f"{d['name']} ({d['id']}, ₹{d['price']})" for d in allowed)
            return results.ok(data, text)
        return run(ctx, work)

    @mcp.tool(
        title="Add to cart",
        description=(
            "Add a dish, change its quantity or remove it. mode \"add\" adds quantity to what is there; mode \"set\" "
            "makes it exactly quantity (\"make it two\"); quantity 0 removes the dish. At most 20 of a dish. One "
            "restaurant per cart: a dish from another restaurant is refused unless replace_cart is true, which "
            "empties the cart first. Every safety rule is checked; a refused dish leaves the cart unchanged. "
            "Returns the cart (rupees, minutes)."),
        annotations=ToolAnnotations(title="Add to cart", **WRITE))
    def add_to_cart(
        ctx: Context,
        dish_id: Annotated[str, Field(description="e.g. D0001", min_length=1, max_length=20)],
        quantity: Annotated[int, Field(description="0 to 20; 0 removes the dish")] = 1,
        mode: Annotated[Literal["add", "set"], Field(description="add (default) or set")] = "add",
        replace_cart: Annotated[bool, Field(description="Empty the cart first if it holds another restaurant")] = False,
        exclude_allergens: Allergens = None,
    ) -> Annotated[CallToolResult, schemas.CartResult]:
        def work(db, profile):
            c = carts.change_item(db, profile, carts.CartChange(
                dish_id=dish_id, quantity=quantity, mode=mode, replace_cart=replace_cart,
                exclude_allergens=list(exclude_allergens or [])))
            return results.ok(_cart(c), _cart_summary(c))
        return run(ctx, work)

    @mcp.tool(
        title="View cart",
        description="The cart: items, total in rupees (no fees), delivery estimate in minutes, warnings.",
        annotations=ToolAnnotations(title="View cart", **READ))
    def view_cart(ctx: Context) -> Annotated[CallToolResult, schemas.CartResult]:
        def work(db, profile):
            c = carts.get(db, profile)
            return results.ok(_cart(c), _cart_summary(c))
        return run(ctx, work)

    @mcp.tool(
        title="Preview order",
        description=(
            "Check the cart again and show the final bill: items, total in rupees (no fees), address and delivery "
            "estimate in minutes. Returns a confirmation_id valid for 10 minutes. Show the preview to the user and "
            "call place_order only after they clearly say yes. max_total is a spending limit in rupees the user "
            "stated; a total above it is refused, a total equal to it is fine. Leave it out to keep the current one."),
        annotations=ToolAnnotations(title="Preview order", **WRITE))
    def preview_order(
        ctx: Context,
        max_total: Annotated[int | None, Field(description="Spending limit in rupees, 1 to 1,000,000")] = None,
    ) -> Annotated[CallToolResult, schemas.PreviewResult]:
        def work(db, profile):
            p = orders.preview(db, profile, orders.UNSET if max_total is None else max_total)
            data = {**{k: p[k] for k in ("confirmation_id", "level", "needs_reconfirmation", "expires_at",
                                         "valid_minutes", "total", "eta_minutes", "address", "city", "max_total",
                                         "extra_allergens", "warnings")},
                    "restaurant": {"id": p["restaurant"]["id"], "name": p["restaurant"]["name"]},
                    "items": [_line(i) for i in p["items"]]}
            lines = ", ".join(f"{i['quantity']} x {i['name']} (₹{i['line_total']})" for i in data["items"])
            text = (f"Preview from {data['restaurant']['name']}: {lines}. Total ₹{p['total']} (no fees), delivery to "
                    f"{p['address']}, {p['city']} in about {p['eta_minutes']} min. confirmation_id: "
                    f"{p['confirmation_id']} (valid {p['valid_minutes']} min). Show this to the user and wait for a "
                    f"clear yes before place_order.")
            if p["needs_reconfirmation"]:
                text += " The total is above ₹2,000, so the user will be asked to confirm twice."
            if p["warnings"]:
                text += " Warnings: " + " ".join(p["warnings"])
            return results.ok(data, text)
        return run(ctx, work)

    @mcp.tool(
        title="Place order",
        description=(
            "Place the order the user said yes to, with the confirmation_id from preview_order. Every rule is "
            "checked again; a changed cart, an expired, used or unknown id is refused. Above ₹2,000 the first call "
            "returns RECONFIRMATION_REQUIRED: show the total, ask again, then call preview_order for a new id."),
        annotations=ToolAnnotations(title="Place order", **DESTRUCTIVE))
    def place_order(
        ctx: Context,
        confirmation_id: Annotated[str, Field(description="From preview_order", min_length=1, max_length=100)],
    ) -> Annotated[CallToolResult, schemas.OrderResult]:
        def work(db, profile):
            o = _order(orders.place(db, profile, confirmation_id))
            return results.ok(o, "Order placed. " + _order_summary(o))
        return run(ctx, work)

    @mcp.tool(
        title="Track order",
        description=("Status of an order (PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED), "
                     "its timeline and minutes left. Without order_id, the user's latest order."),
        annotations=ToolAnnotations(title="Track order", **READ))
    def track_order(
        ctx: Context,
        order_id: Annotated[str | None, Field(description="Order id; leave out for the latest", max_length=100)]
        = None,
    ) -> Annotated[CallToolResult, schemas.OrderResult]:
        def work(db, profile):
            raw = orders.latest_order(db, profile.user_id) if order_id is None \
                else orders.get_order(db, profile.user_id, order_id)
            o = _order(raw)
            return results.ok(o, _order_summary(o))
        return run(ctx, work)

    @mcp.tool(
        title="Cancel order",
        description="Cancel an order. Allowed only while it is PLACED or ACCEPTED; later it is refused.",
        annotations=ToolAnnotations(title="Cancel order", **DESTRUCTIVE))
    def cancel_order(
        ctx: Context,
        order_id: Annotated[str, Field(description="Order id", min_length=1, max_length=100)],
    ) -> Annotated[CallToolResult, schemas.OrderResult]:
        def work(db, profile):
            o = _order(orders.cancel(db, profile.user_id, order_id))
            return results.ok(o, _order_summary(o))
        return run(ctx, work)
