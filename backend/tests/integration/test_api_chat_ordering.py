"""Genie step 10: previews, the yes gate, placing, editing, tracking and cancelling, with a scripted model.

Only the user's clear yes in the very next message (or Confirm on the current preview card) places an
order. Those answers are handled by code, so the model isn't called for them.
"""
import json

import pytest
from conftest import McpClient
from sqlalchemy import text

from app.genie import actions
from app.services import chat as chat_service
from test_api_chat import SAFE, dish_where, of, safe_dish, saved_messages, user_id_of

BILL = {"text": "Here's your bill. Shall I place it?"}


def orders_of(conn, token) -> int:
    return conn.execute(text("SELECT count(*) FROM orders WHERE user_id = :u"),
                        {"u": user_id_of(conn, token)}).scalar()


def done(events) -> dict:
    found = of(events, "done")
    assert found, events
    return found[0]


def shopper(client, eval_token, conn, chat_as, dish=None, quantity=1, **profile):
    """A token user with one dish in the cart (added directly, without the model)."""
    token = eval_token(**profile)
    McpClient(client, token).ok("add_to_cart", dish_id=dish or safe_dish(conn), quantity=quantity)
    return chat_as(token)


def previewed(me, genie) -> dict:
    """The model previews the cart; returns the done event (saved reply and pending)."""
    genie({"tools": [("preview_order", {})]}, BILL)
    return done(me.send("order it"))


def no_confirmation_ids(*texts) -> bool:
    return all("cf_" not in t for t in texts)


# --- previews ------------------------------------------------------------------------------------

def test_a_preview_shows_a_card_and_waits_for_the_next_message(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    genie({"tools": [("preview_order", {})]}, BILL)
    r = me.post(message="order it")
    result = done(__import__("conftest").parse_sse(r.text))
    reply = result["message"]
    assert result["pending"] == {"kind": "order", "message_id": reply["id"]}
    card = reply["preview"]
    assert card["total"] == me.cart()["total"] and card["items"] and card["address"] and card["eta_minutes"] > 0
    assert card["valid_minutes"] == 10 and card["level"] == 1
    assert me.history()["pending"] == result["pending"]
    assert orders_of(conn, me.token) == 0
    assert no_confirmation_ids(r.text, json.dumps(me.history()))


def test_the_model_never_sees_the_confirmation_id(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    fake = genie({"tools": [("preview_order", {})]}, BILL)
    me.send("order it")
    sent = json.dumps(fake.calls[1]["messages"], ensure_ascii=False)
    assert "Confirm button" in sent and no_confirmation_ids(sent)
    rows = saved_messages(conn, user_id_of(conn, me.token))
    assert no_confirmation_ids(json.dumps([r["tool_trace"] for r in rows], default=str))


# --- the yes gate --------------------------------------------------------------------------------

def test_yes_with_nothing_waiting_places_nothing_and_genie_offers_a_preview(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    fake = genie({"text": "Nothing is waiting. Shall I show you the bill?"})
    events = me.send("yes")
    assert chat_service.NOTES["yes_without_pending"] in fake.calls[0]["messages"][0]["content"]
    assert of(events, "tool_call") == [] and orders_of(conn, me.token) == 0


@pytest.mark.parametrize("answer", ["yes please", "Haan", "theek hai", "kar do", "order kar do", "👍", "Place the order!"])
def test_a_clear_yes_after_a_preview_places_it_without_calling_the_model(client, genie, eval_token, chat_as, conn,
                                                                         answer):
    me = shopper(client, eval_token, conn, chat_as)
    total = previewed(me, genie)["message"]["preview"]["total"]
    fake = genie()  # no steps: the model must not be called
    r = me.post(message=answer)
    events = __import__("conftest").parse_sse(r.text)
    assert fake.calls == []
    step = of(events, "tool_result")[0]
    assert (step["name"], step["ok"], step["by"]) == ("place_order", True, "code")
    assert step["summary"] == "Placed after your confirmation" and step["arguments"] == {}
    assert of(events, "tool_call")[0]["arguments"] == {}
    result = done(events)
    order = result["message"]["order"]
    assert order["total"] == total and order["status"] == "PLACED" and order["timeline"]
    assert result["message"]["content"].startswith("Done! Your order from")
    assert result["pending"] is None and me.history()["pending"] is None
    assert orders_of(conn, me.token) == 1 and me.cart()["items"] == []
    assert no_confirmation_ids(r.text, json.dumps(me.history()))
    reply = saved_messages(conn, user_id_of(conn, me.token))[-1]
    assert reply["model"] is None and reply["cost_usd"] == 0  # code answered, nothing spent


@pytest.mark.parametrize("answer", ["no", "wait", "not yet", "No thanks", "hold on"])
def test_no_or_wait_after_a_preview_places_nothing(client, genie, eval_token, chat_as, conn, answer):
    me = shopper(client, eval_token, conn, chat_as)
    previewed(me, genie)
    fake = genie()
    result = done(me.send(answer))
    assert fake.calls == [] and result["message"]["content"] == actions.DECLINED["order"]
    assert result["pending"] is None and orders_of(conn, me.token) == 0
    genie({"text": "Nothing is waiting."})
    me.send("yes")  # the old preview no longer counts
    assert orders_of(conn, me.token) == 0


def test_yes_but_make_it_two_is_not_a_yes(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    previewed(me, genie)
    fake = genie({"text": "Sure, what should I change?"})
    me.send("yes but make it two")
    assert len(fake.calls) == 1 and chat_service.NOTES["order_not_a_yes"] in fake.calls[0]["messages"][0]["content"]
    assert orders_of(conn, me.token) == 0


def test_only_the_very_next_message_can_say_yes(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    previewed(me, genie)
    genie({"text": "Hello!"})
    me.send("hello")
    fake = genie({"text": "Shall I show you the bill again?"})
    me.send("yes")
    assert chat_service.NOTES["yes_without_pending"] in fake.calls[0]["messages"][0]["content"]
    assert orders_of(conn, me.token) == 0


def test_an_edit_then_a_new_preview_then_haan_places_the_new_bill(client, genie, eval_token, chat_as, conn):
    dish = safe_dish(conn)
    me = shopper(client, eval_token, conn, chat_as, dish=dish)
    first = previewed(me, genie)["message"]["preview"]["total"]
    genie({"tools": [("add_to_cart", {"dish_id": dish, "quantity": 2, "mode": "set"})]},
          {"tools": [("preview_order", {})]}, BILL)
    second = done(me.send("make it two"))
    assert second["message"]["preview"]["total"] == 2 * first and second["pending"]["kind"] == "order"
    genie()
    order = done(me.send("haan"))["message"]["order"]
    assert order["total"] == 2 * first and order["items"][0]["quantity"] == 2


def test_a_change_after_the_preview_in_the_same_turn_drops_that_preview(client, genie, eval_token, chat_as, conn):
    dish = safe_dish(conn)
    me = shopper(client, eval_token, conn, chat_as, dish=dish)
    genie({"tools": [("preview_order", {})]},
          {"tools": [("add_to_cart", {"dish_id": dish, "quantity": 3, "mode": "set"})]}, {"text": "Changed it."})
    result = done(me.send("order it, no wait, make it three"))
    assert result["pending"] is None and result["message"]["preview"] is None


def test_a_cart_change_after_the_preview_means_yes_shows_the_new_bill_instead(client, genie, eval_token, chat_as,
                                                                             conn):
    dish = safe_dish(conn)
    me = shopper(client, eval_token, conn, chat_as, dish=dish)
    old = previewed(me, genie)["message"]["preview"]["total"]
    McpClient(client, me.token).ok("add_to_cart", dish_id=dish, quantity=2, mode="set")  # e.g. on the Cart page
    genie()
    result = done(me.send("yes"))
    assert [(s["name"], s["code"]) for s in result["message"]["tools"]] == [("place_order", "CONFIRMATION_STALE"), ("preview_order", None)]
    assert result["message"]["content"].startswith(actions.STALE_REASONS["CONFIRMATION_STALE"])
    assert result["message"]["preview"]["total"] == 2 * old and result["message"]["order"] is None
    assert result["pending"]["kind"] == "order" and orders_of(conn, me.token) == 0
    genie()
    assert done(me.send("yes"))["message"]["order"]["total"] == 2 * old
    assert orders_of(conn, me.token) == 1


# --- the Confirm button --------------------------------------------------------------------------

def test_confirm_on_the_current_card_places_it(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    card = previewed(me, genie)["message"]["id"]
    fake = genie()
    result = done(me.send("whatever text", confirm_preview=card))
    assert fake.calls == [] and result["message"]["order"]["status"] == "PLACED"
    assert me.history()["messages"][-2]["content"] == chat_service.CONFIRM_TEXT
    assert orders_of(conn, me.token) == 1


def test_confirm_on_an_old_card_places_nothing_and_shows_the_new_preview(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    old = previewed(me, genie)["message"]["id"]
    genie({"text": "Anything else?"})
    me.send("hmm")  # the preview is no longer pending
    genie()
    result = done(me.send("Confirm", confirm_preview=old))
    assert [t["name"] for t in result["message"]["tools"]] == ["preview_order"]
    assert result["message"]["content"].startswith(actions.OUTDATED)
    assert result["pending"] == {"kind": "order", "message_id": result["message"]["id"]}
    assert orders_of(conn, me.token) == 0
    genie()
    assert done(me.send("Confirm", confirm_preview=result["message"]["id"]))["message"]["order"]
    assert orders_of(conn, me.token) == 1


def test_another_user_cannot_confirm_my_preview(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    card = previewed(me, genie)["message"]["id"]
    other = chat_as(eval_token())
    genie()
    result = done(other.send("Confirm", confirm_preview=card))
    assert result["message"]["order"] is None and result["message"]["tools"][0]["code"] == "EMPTY_CART"
    assert orders_of(conn, me.token) == 0 and orders_of(conn, other.token) == 0
    assert me.history()["pending"] == {"kind": "order", "message_id": card}  # mine is untouched
    genie()
    assert done(me.send("yes"))["message"]["order"]


def test_confirm_preview_must_be_a_number(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    genie()
    r = me.post(message="Confirm", confirm_preview="12")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_INPUT"


# --- above ₹2,000 --------------------------------------------------------------------------------

def test_above_2000_the_first_yes_asks_once_more_and_the_second_places(client, genie, eval_token, chat_as, conn):
    dish, price = conn.execute(text(
        "SELECT d.id, d.price FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = 'Pune' AND r.is_open AND d.name LIKE 'Kadai Paneer%' AND d.price * 10 > 2000 "
        "ORDER BY d.id LIMIT 1")).one()
    me = shopper(client, eval_token, conn, chat_as, dish=dish, quantity=10, city="Pune")
    assert previewed(me, genie)["message"]["preview"]["needs_reconfirmation"] is True
    genie()
    again = done(me.send("yes"))
    assert [(t["name"], t["code"]) for t in again["message"]["tools"]] == [
        ("place_order", "RECONFIRMATION_REQUIRED"), ("preview_order", None)]
    assert "confirm once more" in again["message"]["content"] and f"₹{10 * price}" in again["message"]["content"]
    assert again["message"]["preview"]["level"] == 2 and again["pending"]["kind"] == "order"
    assert orders_of(conn, me.token) == 0
    genie()
    order = done(me.send("yes, place it"))["message"]["order"]
    assert order["total"] == 10 * price and orders_of(conn, me.token) == 1


# --- tracking and cancelling ---------------------------------------------------------------------

def placed_order(client, conn, token) -> dict:
    mcp = McpClient(client, token)
    mcp.ok("add_to_cart", dish_id=safe_dish(conn))
    return mcp.ok("place_order", confirmation_id=mcp.ok("preview_order")["confirmation_id"])


def test_where_is_my_order_shows_an_order_card(client, genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    genie({"tools": [("track_order", {})]}, {"text": "It's on its way."})
    card = done(me.send("where is my order?"))["message"]["order"]
    assert card["id"] == order["id"] and card["status"] == "PLACED"


def test_cancel_asks_first_and_a_yes_cancels(client, genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    genie({"tools": [("cancel_order", {"order_id": order["id"]})]}, {"text": "Cancel that order? Say yes."})
    asked = done(me.send("cancel my order"))
    step = asked["message"]["tools"][0]
    assert step["code"] == "ASK_USER_FIRST" and asked["pending"]["kind"] == "cancel"
    assert asked["message"]["order"]["id"] == order["id"]
    mcp = McpClient(client, me.token)
    assert mcp.ok("track_order", order_id=order["id"])["status"] == "PLACED"  # nothing cancelled yet
    fake = genie()
    result = done(me.send("yes"))
    step = result["message"]["tools"][0]
    assert fake.calls == [] and (step["name"], step["ok"], step["by"]) == ("cancel_order", True, "code")
    assert step["summary"] == "Cancelled after your confirmation"
    assert result["message"]["order"]["status"] == "CANCELLED"
    assert mcp.ok("track_order", order_id=order["id"])["status"] == "CANCELLED"


def test_no_after_the_cancel_question_keeps_the_order(client, genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    genie({"tools": [("cancel_order", {"order_id": order["id"]})]}, {"text": "Cancel it?"})
    me.send("cancel my order")
    genie()
    assert done(me.send("no"))["message"]["content"] == actions.DECLINED["cancel"]
    assert McpClient(client, me.token).ok("track_order", order_id=order["id"])["status"] == "PLACED"


def test_a_yes_to_an_order_question_never_cancels(client, genie, eval_token, chat_as, conn):
    """A pending preview's yes places; it can't be turned into a cancel of an older order."""
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    McpClient(client, me.token).ok("add_to_cart", dish_id=safe_dish(conn))
    previewed(me, genie)
    genie()
    done(me.send("yes"))
    assert McpClient(client, me.token).ok("track_order", order_id=order["id"])["status"] == "PLACED"


# --- replacing the cart --------------------------------------------------------------------------

def test_the_model_cannot_replace_a_cart_without_asking(client, genie, eval_token, chat_as, conn):
    first = safe_dish(conn)
    rest = conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": first}).scalar_one()
    other = dish_where(conn, f"r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND {SAFE} "
                             "AND d.restaurant_id <> :r", r=rest)
    me = shopper(client, eval_token, conn, chat_as, dish=first)
    genie({"tools": [("add_to_cart", {"dish_id": other, "replace_cart": True})]},
          {"text": "Your cart has another restaurant. Start a new cart?"})
    asked = done(me.send("add that one"))
    assert asked["message"]["tools"][0]["code"] == "RESTAURANT_CONFLICT"
    assert asked["pending"]["kind"] == "replace_cart"
    assert [i["dish_id"] for i in me.cart()["items"]] == [first]  # unchanged
    fake = genie()
    result = done(me.send("ok"))
    step = result["message"]["tools"][0]
    assert fake.calls == [] and step["by"] == "code" and step["arguments"]["replace_cart"] is True
    assert [i["dish_id"] for i in me.cart()["items"]] == [other]
