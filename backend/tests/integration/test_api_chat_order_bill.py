"""An order in the user's words ("order X", "get me X", "X mangwa do", ...) gets the bill in the same reply
as the add, then waits for a yes. Code runs preview_order if the model didn't. "Show me" and "suggest"
never add or preview, a refused dish or a question back gets no bill, and nothing is ever placed
without the user's yes."""
import pytest
from sqlalchemy import text

from app.guardrails.requests import asks_to_order, stated_limit
from test_api_chat import SAFE, of, user_id_of
from test_api_chat_requests import first_dish

BILL = "Here's the current bill"


def done(events) -> dict:
    return of(events, "done")[0]


def masala_dosa(conn):
    return first_dish(conn, f"r.city = 'Mumbai' AND d.veg_type = 'veg' AND d.name LIKE '%Masala Dosa%' AND {SAFE}")


def orders_of(conn, token) -> int:
    return conn.execute(text("SELECT count(*) FROM orders WHERE user_id = :u"),
                        {"u": user_id_of(conn, token)}).scalar_one()


def steps_of(events) -> list[tuple[str, str]]:
    return [(r["name"], r["by"]) for r in of(events, "tool_result")]


@pytest.mark.parametrize("message", ["order a masala dosa", "get me a masala dosa", "I want a masala dosa",
                                     "I'll have the masala dosa", "place an order for a masala dosa",
                                     "masala dosa order karo", "masala dosa mangwa do", "masala dosa bhej do",
                                     "masala dosa chahiye"])
def test_an_order_gets_the_bill_in_the_same_reply(genie, eval_token, chat_as, conn, message):
    dish, name = masala_dosa(conn)
    token = eval_token(diet="veg", city="Mumbai")
    me = chat_as(token)
    fake = genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": f"Added {name} [{dish}] to your cart."})
    events = me.send(message)
    saved = done(events)
    assert steps_of(events) == [("add_to_cart", "genie"), ("preview_order", "code")]
    assert saved["pending"]["kind"] == "order" and saved["message"]["preview"]["items"][0]["dish_id"] == dish
    content = saved["message"]["content"]
    assert content.startswith(f"Added {name}") and BILL in content and content.endswith("confirm if it looks right.")
    assert "NOTE FROM THE APP" in fake.calls[0]["messages"][0]["content"]  # Genie was told to show the bill
    assert orders_of(conn, token) == 0  # nothing placed without a yes
    assert done(me.send("yes"))["message"]["order"]["status"] == "PLACED"
    assert orders_of(conn, token) == 1


def test_when_genie_shows_the_bill_itself_there_is_only_one(genie, eval_token, chat_as, conn):
    dish, name = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"tools": [("preview_order", {})]},
          {"text": f"Added {name} [{dish}]. Here is your bill: say yes to place it."})
    events = me.send("order a masala dosa")
    assert steps_of(events) == [("add_to_cart", "genie"), ("preview_order", "genie")]
    assert done(events)["pending"]["kind"] == "order" and BILL not in done(events)["message"]["content"]


@pytest.mark.parametrize("message", ["show me masala dosa", "suggest a masala dosa", "show me what I can order"])
def test_show_me_and_suggest_never_get_a_bill(genie, eval_token, chat_as, conn, message):
    dish, name = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("search_restaurants", {"query": "masala dosa"})]}, {"text": f"Try {name} [{dish}]."})
    events = me.send(message)
    assert steps_of(events) == [("search_restaurants", "genie")]
    assert done(events)["pending"] is None and done(events)["message"]["preview"] is None
    assert me.cart()["items"] == []


def test_even_if_the_model_adds_on_show_me_code_adds_no_bill(genie, eval_token, chat_as, conn):
    dish, _ = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": "Added."})
    events = me.send("show me masala dosa")
    assert [name for name, _ in steps_of(events)] == ["add_to_cart"] and done(events)["pending"] is None


def test_without_an_order_word_the_add_is_as_before(genie, eval_token, chat_as, conn):
    dish, _ = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    fake = genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": "Added. Say order it when you're ready."})
    events = me.send("something with masala dosa, no peanuts")
    assert steps_of(events) == [("add_to_cart", "genie")] and done(events)["pending"] is None
    assert "NOTE FROM THE APP" not in fake.calls[0]["messages"][0]["content"]


def test_a_refused_dish_gets_no_bill(genie, eval_token, chat_as, conn):
    peanut = first_dish(conn, "r.city = 'Mumbai' AND 'peanut' = ANY(d.allergens)")[0]
    me = chat_as(eval_token(allergens=["peanut"], city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": peanut})]}, {"text": "That has peanuts, so I didn't add it."})
    events = me.send("order it")
    assert [(r["name"], r["code"]) for r in of(events, "tool_result")] == [("add_to_cart", "ALLERGEN_BLOCKED")]
    assert done(events)["pending"] is None and me.cart()["items"] == []


def test_a_question_back_gets_no_bill(genie, eval_token, chat_as, conn):
    dish, name = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": dish})]},
          {"text": f"[ASK] Added {name} [{dish}]. Want a drink with it?"})
    events = me.send("order a masala dosa")
    assert steps_of(events) == [("add_to_cart", "genie")] and done(events)["pending"] is None


def test_a_swap_still_asks_first_and_gets_no_bill(genie, eval_token, chat_as, conn):
    other = first_dish(conn, f"r.city = 'Mumbai' AND d.veg_type = 'veg' AND d.name LIKE '%Idli%' AND {SAFE}")[0]
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": other})]}, {"text": "No masala dosa; Idli instead?"})
    saved = done(me.send("order a masala dosa"))
    assert saved["pending"]["kind"] == "add" and me.cart()["items"] == []


def test_the_browser_sees_the_bill_step_and_card(client, genie, chat_as, conn):
    from test_api_chat import cookie_user
    cookie_user(client, email="bill-browser@example.com", diet="veg")
    dish, name = masala_dosa(conn)
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": f"Added {name} [{dish}]."})
    events = chat_as().send("get me a masala dosa")
    assert [s["text"] for s in of(events, "step")][-1] == "Bill ready"
    saved = done(events)
    assert saved["message"]["preview"]["total"] > 0 and saved["pending"]["kind"] == "order"
    assert "cf_" not in str(events)


def price_of(conn, dish) -> int:
    return conn.execute(text("SELECT price FROM dishes WHERE id = :d"), {"d": dish}).scalar_one()


def test_a_limit_in_the_order_goes_on_the_bill_code_makes(genie, eval_token, chat_as, conn):
    dish, name = masala_dosa(conn)
    me = chat_as(eval_token(diet="veg", city="Mumbai"))
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": f"Added {name} [{dish}]."})
    limit = price_of(conn, dish) + 50
    saved = done(me.send(f"order a masala dosa under {limit}"))
    assert saved["pending"]["kind"] == "order" and saved["message"]["preview"]["max_total"] == limit


def test_a_bill_above_the_limit_in_the_order_is_refused_and_nothing_waits_for_yes(genie, eval_token, chat_as, conn):
    dish, name = masala_dosa(conn)
    token = eval_token(diet="veg", city="Mumbai")
    me = chat_as(token)
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": f"Added {name} [{dish}]."})
    events = me.send(f"get me a masala dosa below ₹{price_of(conn, dish) - 1}")
    assert [(r["name"], r["code"], r["by"]) for r in of(events, "tool_result")] == [
        ("add_to_cart", None, "genie"), ("preview_order", "MAX_TOTAL_EXCEEDED", "code")]
    saved = done(events)
    assert saved["pending"] is None and saved["message"]["preview"] is None and BILL not in saved["message"]["content"]
    assert "limit" in saved["message"]["content"]
    assert orders_of(conn, token) == 0


@pytest.mark.parametrize("message, expected", [
    ("order something spicy under 300 that arrives in 30 minutes", 300), ("get me a biryani below ₹250", 250),
    ("within 500 rs please", 500), ("up to 1,000", 1000), ("max 300", 300), ("300 se kam mein order karo", 300),
    ("biryani 400 ke andar", 400), ("200 tak ka kuch bhej do", 200), ("less than ₹2,000", 2000),
    ("under 300 or below 250", 250), ("under 30 minutes", None), ("within 5 km", None),
    ("order 10 paneer biryanis for the office", None), ("chicken biryani for two", None), ("order 2 dosa", None),
])
def test_stated_limit(message, expected):
    assert stated_limit(message) == expected


@pytest.mark.parametrize("message, expected", [
    ("order a paneer biryani", True), ("get me dosa", True), ("I want idli", True), ("I’ll have the thali", True),
    ("Ill have the thali", True), ("place an order for 2 naan", True), ("biryani order karo", True),
    ("dosa mangwa do", True), ("thali bhej do", True), ("biryani chahiye", True), ("ORDER IT", True),
    ("show me paneer dishes", False), ("suggest something", False), ("track my order", False),
    ("cancel my order", False), ("where is my order", False), ("something spicy under 300", False),
    ("show me what I can order", False), ("my order history", False), ("bordering on spicy", False),
])
def test_order_words(message, expected):
    assert asks_to_order(message) is expected
