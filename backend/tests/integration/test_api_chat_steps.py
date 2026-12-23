"""Who sees what of Genie's work: the browser (login cookie) gets the friendly steps plus "Show details"
(tool, inputs, short summary, time) with GENIE_SHOW_STEPS=1, and neither with 0; access tokens get the
full trace; the full trace is always saved; confirmation ids and tokens are never shown."""
import json

from sqlalchemy import text

from app.core.settings import get_settings
from app.services.steps import _short
from tests.integration.test_api_chat import cookie_user, of, safe_dish, types


def add_and_bill(genie, dish):
    genie({"tools": [("search_restaurants", {"query": "dish"}), ("add_to_cart", {"dish_id": dish}),
                     ("preview_order", {})]},
          {"text": "Here is your bill."})


def dish_name(conn, dish):
    return conn.execute(text("SELECT name FROM dishes WHERE id = :d"), {"d": dish}).scalar_one()


NAMES = ["search_restaurants", "add_to_cart", "preview_order"]


def test_the_browser_gets_friendly_steps_and_details_but_never_the_raw_trace(client, genie, chat_as, conn):
    cookie_user(client)
    dish = safe_dish(conn)
    add_and_bill(genie, dish)
    me = chat_as()
    events = me.send("add it and show the bill")
    assert "tool_call" not in types(events) and "tool_result" not in types(events)
    shown = [s["text"] for s in of(events, "step")]
    assert shown == ["Searched restaurants", f"Added {_short(dish_name(conn, dish))}", "Bill ready"]
    assert all(dish not in s for s in shown)
    live = [s["detail"] for s in of(events, "step")]
    assert [d["tool"] for d in live] == NAMES
    for message in (of(events, "done")[0]["message"], me.history()["messages"][-1]):
        assert not {"tools", "usage", "made_up_dishes", "repeated_instructions"} & set(message)
        assert [s["text"] for s in message["steps"]] == shown
        details = message["details"]
        assert [d["tool"] for d in details] == NAMES and details == live
        assert details[0]["inputs"] == {"query": "dish"} and details[1]["inputs"] == {"dish_id": dish}
        assert all(d["ok"] and isinstance(d["ms"], int) and d["ms"] >= 0 and d["summary"] for d in details)
        assert set(details[0]) == {"id", "tool", "inputs", "summary", "ok", "ms"}
    body = json.dumps(events) + json.dumps(me.history())
    assert "cf_" not in body and "twt_" not in body and "tws_" not in body
    assert '"tool_call"' not in body and '"tool_result"' not in body and '"usage"' not in body


def test_details_hide_confirmation_ids_when_genie_places_an_order(client, genie, chat_as, conn):
    cookie_user(client, email="details-place@example.com")
    add_and_bill(genie, safe_dish(conn))
    me = chat_as()
    me.send("add it and show the bill")
    events = me.send("yes")  # the code places the order with the stored confirmation id
    placed = of(events, "done")[0]["message"]
    assert placed["order"]["status"] == "PLACED"
    details = placed["details"]
    assert [d["tool"] for d in details] == ["place_order"]
    assert details[0]["inputs"] == {} and details[0]["ok"] is True  # the code never records the id
    body = json.dumps(events) + json.dumps(me.history())
    assert "cf_" not in body


def test_steps_off_means_no_steps_at_all(client, genie, chat_as, conn, monkeypatch):
    monkeypatch.setattr(get_settings(), "genie_show_steps", 0)
    cookie_user(client)
    add_and_bill(genie, safe_dish(conn))
    me = chat_as()
    events = me.send("add it and show the bill")
    assert not {"step", "tool_call", "tool_result"} & set(types(events))
    for message in (of(events, "done")[0]["message"], me.history()["messages"][-1]):
        assert not {"steps", "details", "tools"} & set(message)


def test_an_access_token_still_gets_the_full_trace_without_confirmation_ids(genie, eval_token, chat_as, conn):
    add_and_bill(genie, safe_dish(conn))
    me = chat_as(eval_token())
    events = me.send("add it and show the bill")
    assert types(events).count("tool_call") == 3 and types(events).count("tool_result") == 3
    saved = of(events, "done")[0]["message"]
    assert [t["name"] for t in saved["tools"]] == ["search_restaurants", "add_to_cart", "preview_order"]
    assert "usage" in saved and "steps" not in saved and "details" not in saved
    assert me.history()["messages"][-1]["tools"] == saved["tools"]
    assert "cf_" not in json.dumps(events) + json.dumps(me.history())


def test_the_full_trace_is_saved_for_browser_users_too(client, genie, chat_as, conn):
    cookie_user(client, email="saved@example.com")
    add_and_bill(genie, safe_dish(conn))
    chat_as().send("add it and show the bill")
    trace = conn.execute(text(
        "SELECT m.tool_trace FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "JOIN users u ON u.id = c.user_id WHERE u.email = 'saved@example.com' AND m.role = 'assistant'")).scalar_one()
    assert [t["name"] for t in trace["tools"]] == ["search_restaurants", "add_to_cart", "preview_order"]
    assert "cf_" not in json.dumps(trace)
