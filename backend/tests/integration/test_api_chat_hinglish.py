"""Step 12.3: Hinglish in the chat, the Yes / No buttons, allergens stated in chat, and search hints.

Rules: a yes counts only when every word is a yes word (Hinglish and Hindi script included), the question's
own dish words, or filler; "mat" / "nahi" / "but" never make a yes. The Yes / No buttons count only for the
question still open. An allergen word in a typed message counts only next to an avoid word. A search that
matches no dish says which words did and what to try; the "never swap without asking" check still applies.
"""
import re

import pytest
from conftest import McpClient
from sqlalchemy import text

from app.genie import actions
from app.services import chat as chat_service
from test_api_chat import SAFE, dish_where, last_tool_data, safe_dish
from test_api_chat_ordering import done, placed_order


def name_of(conn, dish_id: str) -> str:
    return conn.execute(text("SELECT name FROM dishes WHERE id = :d"), {"d": dish_id}).scalar_one()


def two_restaurants(conn) -> tuple[str, str]:
    first = safe_dish(conn)
    rest = conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": first}).scalar_one()
    other = dish_where(conn, f"r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND {SAFE} "
                             "AND d.restaurant_id <> :r", r=rest)
    return first, other


def asked_to_replace(client, genie, eval_token, chat_as, conn):
    """Your chat from Chennai, in Mumbai: a dish in the cart, then Genie asks to replace it with another
    restaurant's dish. Returns (me, first dish, other dish, the reply that asked)."""
    first, other = two_restaurants(conn)
    me = chat_as(eval_token())
    McpClient(client, me.token).ok("add_to_cart", dish_id=first)
    genie({"tools": [("add_to_cart", {"dish_id": other})]},
          {"text": "Your cart has another restaurant's dishes. Start a new cart with this one?"})
    asked = done(me.send("ye wala chahiye"))
    assert asked["pending"]["kind"] == "replace_cart"
    return me, first, other, asked


def cart_ids(me) -> list[str]:
    return [i["dish_id"] for i in me.cart()["items"]]


# --- your chat, replayed: a Hinglish yes to "start a new cart?" -----------------------------------

@pytest.mark.parametrize("answer", ["ha kar do", "haan ji", "bilkul", "हाँ"])
def test_a_hinglish_yes_replaces_the_cart_without_the_model(client, genie, eval_token, chat_as, conn, answer):
    me, _, other, _ = asked_to_replace(client, genie, eval_token, chat_as, conn)
    fake = genie()
    result = done(me.send(answer))
    assert fake.calls == [] and result["message"]["tools"][0]["by"] == "code"
    assert cart_ids(me) == [other]


def test_a_yes_may_name_the_dish_it_asks_about(client, genie, eval_token, chat_as, conn):
    """"ye thali order kar do": the dish's own words may be in the yes."""
    me, _, other, _ = asked_to_replace(client, genie, eval_token, chat_as, conn)
    word = max(re.findall(r"[a-z]+", name_of(conn, other).lower()), key=len)
    fake = genie()
    done(me.send(f"ye {word} order kar do"))
    assert fake.calls == [] and cart_ids(me) == [other]


@pytest.mark.parametrize("answer", ["ha but do kar do", "haan 2 kar do", "ye thali nahi", "kuch aur dikhao"])
def test_anything_else_never_replaces_the_cart(client, genie, eval_token, chat_as, conn, answer):
    me, first, _, _ = asked_to_replace(client, genie, eval_token, chat_as, conn)
    fake = genie({"text": "Okay. What would you like instead?"})
    done(me.send(answer))
    assert len(fake.calls) == 1 and cart_ids(me) == [first]  # the model answered; the cart is unchanged


def test_when_genie_asks_again_it_says_how_to_answer(client, genie, eval_token, chat_as, conn):
    me, first, other, _ = asked_to_replace(client, genie, eval_token, chat_as, conn)
    genie({"tools": [("add_to_cart", {"dish_id": other})]}, {"text": "Should I start a new cart with it?"})
    again = done(me.send("matlab?"))
    assert again["pending"]["kind"] == "replace_cart" and cart_ids(me) == [first]
    assert again["message"]["content"].endswith(chat_service.ASK_AGAIN["replace_cart"])


def test_a_first_question_has_no_hint(client, genie, eval_token, chat_as, conn):
    _, _, _, asked = asked_to_replace(client, genie, eval_token, chat_as, conn)
    assert "Tap Yes" not in asked["message"]["content"]


# --- "mat karo" is never a yes --------------------------------------------------------------------

@pytest.mark.parametrize("answer", ["cancel mat karo", "mat karo", "rehne do", "नहीं"])
def test_cancel_mat_karo_keeps_the_order(client, genie, eval_token, chat_as, conn, answer):
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    genie({"tools": [("cancel_order", {"order_id": order["id"]})]}, {"text": "Cancel it?"})
    assert done(me.send("mera order cancel kar do"))["pending"]["kind"] == "cancel"
    fake = genie()
    assert done(me.send(answer))["message"]["content"] == actions.DECLINED["cancel"]
    assert fake.calls == []
    assert McpClient(client, me.token).ok("track_order", order_id=order["id"])["status"] == "PLACED"


def test_haan_cancel_kar_do_cancels_a_pending_cancel(client, genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    order = placed_order(client, conn, me.token)
    genie({"tools": [("cancel_order", {"order_id": order["id"]})]}, {"text": "Cancel it?"})
    me.send("cancel my order")
    genie()
    done(me.send("haan cancel kar do"))
    assert McpClient(client, me.token).ok("track_order", order_id=order["id"])["status"] == "CANCELLED"


# --- the Yes / No buttons -------------------------------------------------------------------------

def tap(me, choice, reply_id):
    r = me.post(answer=choice, answer_to=reply_id)
    assert r.status_code == 200, r.text
    return done(__import__("conftest").parse_sse(r.text))


def test_yes_button_replaces_and_no_button_keeps(client, genie, eval_token, chat_as, conn):
    me, first, other, asked = asked_to_replace(client, genie, eval_token, chat_as, conn)
    fake = genie()
    result = tap(me, "no", asked["message"]["id"])
    assert result["message"]["content"] == actions.DECLINED["replace_cart"] and cart_ids(me) == [first]
    genie({"tools": [("add_to_cart", {"dish_id": other})]}, {"text": "Start a new cart?"})
    asked = done(me.send("ye wala chahiye"))
    genie()
    tap(me, "yes", asked["message"]["id"])
    assert fake.calls == [] and cart_ids(me) == [other]
    shown = [m["content"] for m in me.history()["messages"] if m["role"] == "user"]
    assert shown[-1] == "Yes" and shown[-3] == "No"


def test_a_button_on_an_old_question_does_nothing(client, genie, eval_token, chat_as, conn):
    me, first, other, old = asked_to_replace(client, genie, eval_token, chat_as, conn)
    genie({"tools": [("add_to_cart", {"dish_id": other})]}, {"text": "Start a new cart?"})
    done(me.send("hmm"))  # asked again: the first question is no longer open
    fake = genie()
    result = tap(me, "yes", old["message"]["id"])
    assert result["message"]["content"] == actions.STALE_QUESTION and result["pending"] is None
    assert fake.calls == [] and cart_ids(me) == [first]


def test_a_button_never_answers_another_users_question(client, genie, eval_token, chat_as, conn):
    _, first, _, asked = asked_to_replace(client, genie, eval_token, chat_as, conn)
    stranger = chat_as(eval_token())
    genie()
    assert tap(stranger, "yes", asked["message"]["id"])["message"]["content"] == actions.STALE_QUESTION
    assert cart_ids(stranger) == []


def test_a_button_never_places_an_order(client, genie, eval_token, chat_as, conn):
    """A bill is confirmed only with Confirm (or a typed yes), never with a Yes button."""
    me = chat_as(eval_token())
    McpClient(client, me.token).ok("add_to_cart", dish_id=safe_dish(conn))
    genie({"tools": [("preview_order", {})]}, {"text": "Here's your bill."})
    bill = done(me.send("order kar do"))
    assert bill["pending"]["kind"] == "order"
    genie()
    assert tap(me, "yes", bill["message"]["id"])["message"]["content"] == actions.STALE_QUESTION
    assert McpClient(client, me.token).call("track_order").get("isError") is True  # no order


@pytest.mark.parametrize("body", [{"answer": "yes"}, {"answer_to": 5}, {"answer": "maybe", "answer_to": 5}])
def test_a_button_needs_both_fields(client, eval_token, chat_as, body):
    r = chat_as(eval_token()).post(**body)
    assert r.status_code == 422 and "error" in r.json()


# --- allergens stated in chat ---------------------------------------------------------------------

@pytest.mark.parametrize("message, expected", [
    ("doodh se allergy hai", ["dairy"]),
    ("bina mungfali kuch spicy", ["peanut"]),
    ("moongphali nahi chahiye", ["peanut"]),
    ("pyaaz mat daalna", ["onion"]),
    ("anda curry jaisa kuch order kar do", []),
])
def test_an_allergen_word_counts_only_with_an_avoid_word(client, genie, eval_token, chat_as, message, expected):
    me = chat_as(eval_token(diet="nonveg"))
    fake = genie({"text": "[ASK] What would you like?"})
    done(me.send(message))
    assert me.cart()["extra_allergens"] == expected  # by code: the fake model passed no allergens
    assert f"Allergens added in chat: {', '.join(expected) or 'none'}." in fake.calls[0]["messages"][0]["content"]


def test_machli_se_allergy_blocks_fish_dishes(client, genie, eval_token, chat_as, conn):
    fish = dish_where(conn, "r.is_open AND ('fish' = ANY(d.allergens) OR 'fish' = ANY(d.inferred_allergens))")
    city = conn.execute(text("SELECT r.city FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                             "WHERE d.id = :d"), {"d": fish}).scalar_one()
    me = chat_as(eval_token(diet="nonveg", city=city))
    mcp = McpClient(client, me.token)
    mcp.ok("add_to_cart", dish_id=fish)  # allowed before the message
    mcp.ok("add_to_cart", dish_id=fish, quantity=0)
    genie({"text": "[ASK] Koi aur dish?"})
    done(me.send("mujhe machli se allergy hai"))
    assert McpClient(client, me.token).refused("add_to_cart", dish_id=fish)["code"] == "ALLERGEN_BLOCKED"


def test_a_button_or_chip_adds_no_allergens(client, genie, eval_token, chat_as, conn):
    me, _, _, asked = asked_to_replace(client, genie, eval_token, chat_as, conn)
    genie()
    tap(me, "no", asked["message"]["id"])
    assert me.cart()["extra_allergens"] == []


# --- search hints and the swap check --------------------------------------------------------------

def test_roti_sabji_gets_dish_words_to_try(client, eval_mcp):
    mcp = eval_mcp(diet="veg", city="Chennai")
    found = mcp.ok("search_restaurants", query="roti sabji")
    hint = found["word_hint"]
    assert found["restaurants"] == [] and hint["words_found_alone"] == []
    assert "paneer" in hint["try_instead"]["sabji"] and "paneer" in hint["search_again_with"]
    for word in hint["search_again_with"]:  # only words that find a dish this user can order here
        assert mcp.ok("search_restaurants", query=word)["restaurants"], word
    assert set(hint["try_instead"].get("roti", [])) <= {"paratha", "puri", "bhature"}


def test_a_search_that_finds_dishes_has_no_hint(client, eval_mcp):
    assert eval_mcp(diet="veg", city="Chennai").ok("search_restaurants", query="paneer")["word_hint"] is None


def test_the_looser_search_still_needs_a_yes_for_another_dish(client, genie, eval_token, chat_as, conn):
    """"paneer noodles": no dish has both words. The hint names both, Genie searches "paneer" and tries to add
    a paneer dish: that is a different dish from the one asked for, so it is offered, not added."""
    both = conn.execute(text("SELECT count(*) FROM dishes WHERE name ILIKE '%paneer%' AND name ILIKE '%noodles%'"))
    assert both.scalar_one() == 0
    paneer = dish_where(conn, f"r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.name ILIKE '%paneer%'")
    me = chat_as(eval_token(diet="veg"))
    fake = genie({"tools": [("search_restaurants", {"query": "paneer noodles"})]},
                 {"tools": [("search_restaurants", {"query": "paneer"})]},
                 {"tools": [("add_to_cart", {"dish_id": paneer})]},
                 {"text": f"No paneer noodles here. Want this paneer dish [{paneer}] instead?"})
    result = done(me.send("paneer noodles chahiye"))
    seen = last_tool_data(fake.calls[1]["messages"])  # what the model got back from the first search
    assert seen["word_hint"]["words_found_alone"] == ["paneer", "noodles"]
    steps = result["message"]["tools"]
    assert steps[2]["code"] == "ASK_BEFORE_SWAPPING" and result["pending"]["kind"] == "add"
    assert cart_ids(me) == []
