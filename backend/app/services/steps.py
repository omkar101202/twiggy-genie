"""The short, friendly steps shown under a Genie reply in the browser ("🔎 Searched restaurants · 🛒 Added
Idli Sambar · 🧾 Bill ready"), built from the saved trace.

- No ids, codes, inputs, results or timings: only an icon and a few plain words.
- Dish names come from the database by id, never from the model's text, and are cut short (they are
  dataset text: shown as text, never followed).
- GENIE_SHOW_STEPS=0 means no steps at all (the API leaves them out).
- Browsers get only these steps. Access tokens (eval scripts, MCP-style clients) still get the full trace;
  confirmation ids are never in it (genie/mcp_client.py removes them).
"""
from collections.abc import Callable

NAME_CHARS = 32

# Refusals that are part of the plan, not failures: Genie asked the user first.
_ASKED = {
    "RESTAURANT_CONFLICT": ("🛒", "Asked before changing restaurants"),
    "ASK_USER_FIRST": ("✋", "Asked before cancelling"),
    "ASK_BEFORE_SWAPPING": ("✋", "Asked before swapping a dish"),
    "RECONFIRMATION_REQUIRED": ("✋", "Asked you to confirm again"),
}
_NOT_PLACED = {"CONFIRMATION_STALE", "CONFIRMATION_EXPIRED", "CONFIRMATION_USED", "CONFIRMATION_NOT_FOUND"}


def _short(name: str) -> str:
    name = " ".join(name.split())
    return name if len(name) <= NAME_CHARS else name[:NAME_CHARS - 1] + "…"


def step(tool: dict, dish_name: Callable[[str], str | None]) -> dict:
    """One trace entry as {"id", "icon", "text"}. dish_name(dish_id) looks a dish up (None if unknown)."""
    name, code, ok = tool.get("name"), tool.get("code"), bool(tool.get("ok"))
    args = tool.get("arguments") if isinstance(tool.get("arguments"), dict) else {}
    if code in _ASKED:
        icon, text = _ASKED[code]
    elif code in _NOT_PLACED:
        icon, text = "⛔", "Bill was out of date: not placed"
    elif not ok:
        icon, text = "⛔", "Couldn't add that" if name == "add_to_cart" else "Couldn't do that"
    elif name == "search_restaurants":
        icon, text = "🔎", "Searched restaurants"
    elif name == "get_menu":
        icon, text = "📖", "Opened a menu"
    elif name == "add_to_cart":
        dish = dish_name(args["dish_id"]) if isinstance(args.get("dish_id"), str) else None
        removed = args.get("quantity") == 0
        icon = "🛒"
        text = (f"Removed {_short(dish)}" if removed else f"Added {_short(dish)}") if dish \
            else ("Removed from cart" if removed else "Updated your cart")
    elif name == "view_cart":
        icon, text = "🛒", "Checked your cart"
    elif name == "preview_order":
        icon, text = "🧾", "Bill ready"
    elif name == "place_order":
        icon, text = "✅", "Order placed"
    elif name == "cancel_order":
        icon, text = "✅", "Order cancelled"
    elif name == "track_order":
        icon, text = "🛵", "Checked your order"
    else:
        icon, text = "⚙️", "Done"
    return {"id": str(tool.get("id", "")), "icon": icon, "text": text}


def steps(tools: list[dict], dish_name: Callable[[str], str | None]) -> list[dict]:
    return [step(t, dish_name) for t in tools or []]
