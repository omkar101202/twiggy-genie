"""The friendly steps under a Genie reply: an icon and a few plain words, never ids or technical words."""
import re

import pytest

from app.services.steps import step, steps

NAMES = {"D0090": "Idli Sambar", "D0001": "A very long dish name that goes on and on and on"}
TECHNICAL = re.compile(r"\b(D\d{3,}|R\d{3,}|cf_|twt_|tool|arguments|ms|code|error|[A-Z_]{6,})\b")


def name(dish_id):
    return NAMES.get(dish_id)


def entry(name_, ok=True, code=None, **arguments):
    return {"id": "call_1", "name": name_, "arguments": arguments, "ok": ok, "code": code,
            "summary": "Added 1 x Idli Sambar (D0090), cart total ₹90", "ms": 12, "by": "genie"}


@pytest.mark.parametrize("tool, text", [
    (entry("search_restaurants", query="paneer"), "Searched restaurants"),
    (entry("get_menu", restaurant_id="R001"), "Opened a menu"),
    (entry("add_to_cart", dish_id="D0090", quantity=1), "Added Idli Sambar"),
    (entry("add_to_cart", dish_id="D0090", quantity=0), "Removed Idli Sambar"),
    (entry("add_to_cart", dish_id="D9999"), "Updated your cart"),
    (entry("view_cart"), "Checked your cart"),
    (entry("preview_order"), "Bill ready"),
    (entry("place_order"), "Order placed"),
    (entry("cancel_order", order_id="x"), "Order cancelled"),
    (entry("track_order"), "Checked your order"),
    (entry("add_to_cart", ok=False, code="RESTAURANT_CONFLICT", dish_id="D0090"), "Asked before changing restaurants"),
    (entry("add_to_cart", ok=False, code="DIET_CONFLICT", dish_id="D0090"), "Couldn't add that"),
    (entry("place_order", ok=False, code="CONFIRMATION_STALE"), "Bill was out of date: not placed"),
])
def test_each_step_is_a_few_plain_words(tool, text):
    s = step(tool, name)
    assert s["text"] == text and s["icon"]
    assert set(s) == {"id", "icon", "text"}
    assert not TECHNICAL.search(s["text"])


def test_long_dish_names_are_cut_and_nothing_from_the_trace_leaks():
    s = step(entry("add_to_cart", dish_id="D0001"), name)
    assert len(s["text"]) <= len("Added ") + 32 and s["text"].endswith("…")
    shown = " ".join(x["text"] for x in steps([entry("add_to_cart", dish_id="D0090")], name))
    assert "D0090" not in shown and "₹90" not in shown and "12" not in shown


def test_no_tools_means_no_steps():
    assert steps([], name) == [] and steps(None, name) == []
