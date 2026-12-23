"""What the browser shows of Genie's work under a reply, built from the saved trace.

- The step line ("🔎 Searched restaurants · 🛒 Added Idli Sambar · 🧾 Bill ready"): an icon and a few plain
  words per tool, no ids, codes, inputs or timings. Dish names come from the database by id, never from
  the model's text, and are cut short (they are dataset text: shown as text, never followed).
- "Show details" (closed by default): per tool, its name, inputs, a short result summary and the time
  taken. Confirmation ids and tokens are never shown: the trace never holds a confirmation id
  (genie/mcp_client.py removes them), and details() hides such keys and anything shaped like one again.
- GENIE_SHOW_STEPS=1 (default) gives both; 0 gives neither (the API leaves them out).
- Access tokens (eval scripts, MCP-style clients) get the full trace instead.
"""
import re
from collections.abc import Callable

NAME_CHARS = 32
SUMMARY_CHARS = 200
VALUE_CHARS = 120
HIDDEN = "(hidden)"
_SECRET_KEYS = {"confirmation_id", "parent_id", "token", "authorization", "password"}
_SECRET = re.compile(r"\b(?:cf|twt|tws|twi)_[A-Za-z0-9_-]+")  # confirmation ids, access, session, internal keys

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


def _clean_text(value: str, limit: int) -> str:
    value = _SECRET.sub(HIDDEN, " ".join(value.split()))
    return value if len(value) <= limit else value[:limit - 1] + "…"


def _clean(value, depth: int = 0):
    """Inputs as shown: secret keys and secret-shaped text hidden, long text cut, nesting kept shallow."""
    if isinstance(value, dict):
        if depth >= 2:
            return "{…}"
        return {str(k): HIDDEN if str(k).lower() in _SECRET_KEYS else _clean(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v, depth + 1) for v in value[:10]] + (["…"] if len(value) > 10 else [])
    if isinstance(value, str):
        return _clean_text(value, VALUE_CHARS)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _clean_text(str(value), VALUE_CHARS)


def detail(tool: dict) -> dict:
    """One trace entry for "Show details": {"id", "tool", "inputs", "summary", "ok", "ms"}."""
    args = tool.get("arguments")
    ms = tool.get("ms")
    return {
        "id": str(tool.get("id", "")),
        "tool": str(tool.get("name") or ""),
        "inputs": _clean(args) if isinstance(args, dict) else _clean_text(str(args or ""), VALUE_CHARS),
        "summary": _clean_text(str(tool.get("summary") or ""), SUMMARY_CHARS),
        "ok": bool(tool.get("ok")),
        "ms": ms if isinstance(ms, int) and not isinstance(ms, bool) and ms >= 0 else None,
    }


def details(tools: list[dict]) -> list[dict]:
    return [detail(t) for t in tools or []]
