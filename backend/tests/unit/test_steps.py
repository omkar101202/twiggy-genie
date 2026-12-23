"""What the browser shows under a Genie reply: the friendly steps (an icon and a few plain words, never ids
or technical words) and "Show details" (tool, inputs, summary, time; never confirmation ids or tokens)."""
import json
import re

import pytest

from app.services.steps import HIDDEN, detail, details, step, steps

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
    assert details([]) == [] and details(None) == []


# --- Show details ---------------------------------------------------------------------------------

def test_details_show_the_tool_its_inputs_a_summary_and_the_time():
    d = detail(entry("add_to_cart", dish_id="D0090", quantity=2, mode="set"))
    assert d == {"id": "call_1", "tool": "add_to_cart", "inputs": {"dish_id": "D0090", "quantity": 2, "mode": "set"},
                 "summary": "Added 1 x Idli Sambar (D0090), cart total ₹90", "ok": True, "ms": 12}


SECRETS = ["cf_AbC123-xyz_987", "twt_abcdefghijklmnopqrstuvwxyz0123456789", "tws_SeSsIoN123", "twi_internal456"]


def test_confirmation_ids_and_tokens_are_never_shown():
    tool = entry("place_order", confirmation_id=SECRETS[0], parent_id="cf_parent1", token=SECRETS[1],
                 Authorization=f"Bearer {SECRETS[1]}", note=f"session {SECRETS[2]} and {SECRETS[3]}",
                 nested={"inner": SECRETS[0]})
    tool["summary"] = f"Placed with {SECRETS[0]}; key {SECRETS[1]}"
    d = detail(tool)
    shown = json.dumps(d)
    assert not any(s in shown for s in SECRETS) and "cf_parent1" not in shown
    assert d["inputs"]["confirmation_id"] == d["inputs"]["parent_id"] == d["inputs"]["token"] == HIDDEN
    assert d["inputs"]["Authorization"] == HIDDEN and d["inputs"]["nested"] == {"inner": HIDDEN}
    assert d["inputs"]["note"] == f"session {HIDDEN} and {HIDDEN}"
    assert d["summary"] == f"Placed with {HIDDEN}; key {HIDDEN}"


def test_long_text_is_cut_and_odd_inputs_are_safe():
    d = detail({**entry("search_restaurants"), "arguments": {"query": "x" * 500}, "summary": "y" * 500})
    assert len(d["inputs"]["query"]) == 120 and d["inputs"]["query"].endswith("…")
    assert len(d["summary"]) == 200 and d["summary"].endswith("…")
    raw = detail({**entry("search_restaurants"), "arguments": '{"broken json', "ms": True})
    assert raw["inputs"] == '{"broken json' and raw["ms"] is None
    assert detail({"name": "view_cart"}) == {"id": "", "tool": "view_cart", "inputs": "", "summary": "", "ok": False,
                                             "ms": None}
