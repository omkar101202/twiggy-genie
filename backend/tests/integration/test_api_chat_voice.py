"""Step 12.4: every Genie reply carries `spoken`, the only text the browser reads aloud. No ids or
confirmation ids; a bill says its total, delivery time and how to confirm; above ₹2,000 the second bill
says the total and asks again."""
import json

from conftest import McpClient
from sqlalchemy import text

from app.services.speech import ASK_TO_ORDER
from test_api_chat import safe_dish
from test_api_chat_ordering import BILL, done, previewed, shopper


def price_of(conn, dish_id: str) -> int:
    return conn.execute(text("SELECT price FROM dishes WHERE id = :d"), {"d": dish_id}).scalar_one()


def name_of(conn, dish_id: str) -> str:
    return conn.execute(text("SELECT name FROM dishes WHERE id = :d"), {"d": dish_id}).scalar_one()


def test_a_reply_is_spoken_without_dish_ids(client, genie, eval_token, chat_as, conn):
    dish = safe_dish(conn)
    me = shopper(client, eval_token, conn, chat_as, dish=dish)  # in the cart, so Genie may name it
    genie({"text": f"Your cart has {name_of(conn, dish)} [{dish}] for ₹{price_of(conn, dish)}."})
    reply = done(me.send("what's in my cart?"))["message"]
    assert dish in reply["content"] and dish not in reply["spoken"] and "[" not in reply["spoken"]
    assert f"{price_of(conn, dish):,} rupees" in reply["spoken"] and "₹" not in reply["spoken"]


def test_a_bill_is_spoken_with_its_total_delivery_time_and_how_to_confirm(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    reply = previewed(me, genie)["message"]
    card = reply["preview"]
    assert reply["spoken"].endswith(
        f"Your bill is {card['total']:,} rupees, delivered in about {card['eta_minutes']} minutes. {ASK_TO_ORDER}")
    assert "cf_" not in json.dumps(reply)


def test_the_second_bill_above_2000_says_the_total_and_asks_again(client, genie, eval_token, chat_as, conn):
    dish = safe_dish(conn)
    me = shopper(client, eval_token, conn, chat_as, dish=dish, quantity=2000 // price_of(conn, dish) + 1)
    first = previewed(me, genie)["message"]
    assert first["spoken"] == (f"Your bill is {first['preview']['total']:,} rupees, delivered in about "
                               f"{first['preview']['eta_minutes']} minutes. {ASK_TO_ORDER}")  # "Shall I place it?" goes
    genie()
    again = done(me.send("haan kar do"))["message"]  # the first yes above ₹2,000: confirm once more
    total = again["preview"]["total"]
    assert again["preview"]["level"] == 2 and total > 2000
    assert again["spoken"] == (f"This order is {total:,} rupees, above 2,000 rupees, so please confirm once more. "
                               f"{ASK_TO_ORDER}")


def test_a_placed_order_is_spoken_without_its_id(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    previewed(me, genie)
    genie()
    reply = done(me.send("yes"))["message"]
    order_id = reply["order"]["id"]
    assert reply["spoken"].startswith("Done! Your order from") and "rupees" in reply["spoken"]
    assert order_id not in reply["spoken"] and order_id[:8] not in reply["spoken"]


def test_history_has_spoken_text_for_genie_only(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    genie({"tools": [("preview_order", {})]}, BILL)
    me.send("order it")
    messages = me.history()["messages"]
    assert all(("spoken" in m) == (m["role"] == "assistant") for m in messages)
    assert messages[-1]["spoken"].endswith(ASK_TO_ORDER)


def test_spoken_text_is_built_from_the_reply_never_the_trace(client, genie, eval_token, chat_as, conn):
    """A tool's result (names, ids, its summary) stays out of what is read aloud."""
    me = chat_as(eval_token())
    McpClient(client, me.token).ok("add_to_cart", dish_id=safe_dish(conn))
    genie({"tools": [("view_cart", {})]}, {"text": "You have one dish in your cart."})
    reply = done(me.send("what's in my cart?"))["message"]
    assert reply["tools"] and reply["spoken"] == "You have one dish in your cart."


# --- a message the mic sent by itself never answers a waiting question -----------------------------

from app.genie import actions  # noqa: E402
from test_api_chat_ordering import orders_of, placed_order  # noqa: E402
from test_api_chat_hinglish import asked_to_replace, cart_ids  # noqa: E402


def test_a_mic_sent_yes_never_places_the_bill(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    bill = previewed(me, genie)
    fake = genie()
    held = done(me.send("haan kar do", voice_auto=True))
    assert held["message"]["content"] == actions.HELD["order"] and fake.calls == []
    assert orders_of(conn, me.token) == 0
    assert held["pending"] == bill["pending"]  # the same bill is still open, on its own card
    placed = done(me.send("yes"))  # a typed yes still answers the same bill
    assert placed["message"]["order"] and orders_of(conn, me.token) == 1


def test_confirm_on_the_bill_still_works_after_a_mic_sent_message(client, genie, eval_token, chat_as, conn):
    me = shopper(client, eval_token, conn, chat_as)
    bill = previewed(me, genie)
    genie()
    done(me.send("yes", voice_auto=True))
    r = me.post(confirm_preview=bill["message"]["id"])
    assert r.status_code == 200 and orders_of(conn, me.token) == 1


def test_a_mic_sent_yes_never_replaces_a_cart_or_cancels(client, genie, eval_token, chat_as, conn):
    me, first, _, asked = asked_to_replace(client, genie, eval_token, chat_as, conn)
    fake = genie()
    held = done(me.send("ha kar do", voice_auto=True))
    assert held["message"]["content"] == actions.HELD["other"] and fake.calls == []
    assert cart_ids(me) == [first] and held["pending"] == asked["pending"]

    other = chat_as(eval_token())
    order = placed_order(client, conn, other.token)
    genie({"tools": [("cancel_order", {"order_id": order["id"]})]}, {"text": "Cancel it?"})
    done(other.send("cancel my order"))
    genie()
    done(other.send("yes", voice_auto=True))
    assert McpClient(client, other.token).ok("track_order", order_id=order["id"])["status"] == "PLACED"


def test_a_mic_sent_message_with_nothing_waiting_is_an_ordinary_message(client, genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    fake = genie({"text": "[ASK] Veg or non-veg?"})
    done(me.send("kuch spicy chahiye", voice_auto=True))
    assert len(fake.calls) == 1
