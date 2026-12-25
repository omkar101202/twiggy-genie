"""Genie's /api/chat with a scripted model (FakeLLM): the real /mcp tools, services and database."""
import json
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.genie import prompt
from app.genie.llm import LLMUnavailable
from app.genie.loop import MAX_STEPS, TOO_MANY_STEPS
from app.genie.mcp_client import GENIE_TOOLS
from app.services import chat as chat_service
from app.services import tokens

SAFE = "cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 AND d.allergens_known"


def dish_where(conn, where: str, **params) -> str:
    return conn.execute(text(f"SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                             f"WHERE {where} ORDER BY d.id LIMIT 1"), params).scalar_one()


def safe_dish(conn, city="Mumbai") -> str:
    return dish_where(conn, f"r.city = :c AND r.is_open AND d.veg_type = 'veg' AND {SAFE}", c=city)


def types(events) -> list[str]:
    return [e for e, _ in events]


def of(events, kind) -> list[dict]:
    return [d for e, d in events if e == kind]


def last_tool_data(messages) -> dict:
    content = [m for m in messages if m["role"] == "tool"][-1]["content"]
    assert content.startswith(prompt.TOOL_RESULT_PREFIX)
    return json.loads(content[len(prompt.TOOL_RESULT_PREFIX):])


def user_id_of(conn, token: str):
    return conn.execute(text("SELECT user_id FROM api_tokens WHERE token_hash = :h"),
                        {"h": tokens.hash_token(token)}).scalar_one()


def saved_messages(conn, user_id) -> list[dict]:
    rows = conn.execute(text(
        "SELECT m.role, m.content, m.model, m.input_tokens, m.output_tokens, m.cost_usd, m.latency_ms, m.tool_trace "
        "FROM messages m JOIN conversations c ON c.id = m.conversation_id WHERE c.user_id = :u ORDER BY m.id"),
        {"u": user_id}).mappings()
    return [dict(r) for r in rows]


def cookie_user(client, email="genie@example.com", **profile):
    assert client.post("/api/auth/signup", json={"email": email, "password": "password 123"}).status_code in (200, 201)
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "1 Test Road", **profile}
    assert client.put("/api/profile", json=body).status_code == 200


# --- who may chat ---------------------------------------------------------------------------------

def test_chat_needs_a_login_or_a_token(client, genie):
    fake = genie({"text": "hi"})
    for r in (client.post("/api/chat", json={"message": "hi"}), client.get("/api/chat"),
              client.post("/api/chat", json={"message": "hi"}, headers={"Authorization": "Bearer twt_wrong"})):
        assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert fake.calls == []


def test_the_login_cookie_works(client, genie, chat_as):
    cookie_user(client)
    genie({"text": "Hello! What would you like to eat?"})
    events = chat_as().send("hi")
    assert types(events)[0] == "start" and types(events)[-1] == "done"
    assert [m["role"] for m in chat_as().history()["messages"]] == ["user", "assistant"]


def test_an_eval_token_works_as_a_bearer_token(genie, eval_token, chat_as):
    genie({"text": "Hello!"})
    events = chat_as(eval_token()).send("hi")
    assert of(events, "done")[0]["message"]["content"] == "Hello!"


def test_genie_needs_a_profile(client, genie, chat_as):
    assert client.post("/api/auth/signup", json={"email": "np@example.com", "password": "password 123"}).status_code \
        in (200, 201)
    fake = genie({"text": "hi"})
    r = chat_as().post(message="hi")
    assert r.json()["error"]["code"] == "PROFILE_NOT_SET"
    assert fake.calls == []


def test_genie_not_configured_is_a_clear_error(client, eval_token, chat_as, monkeypatch):
    from app.core.settings import get_settings
    monkeypatch.setattr(get_settings(), "llm_api_key", "")
    r = chat_as(eval_token()).post(message="hi")
    assert r.status_code == 503 and r.json()["error"]["code"] == "GENIE_NOT_CONFIGURED"


# --- the main flow: "something spicy under 300" ---------------------------------------------------

def pick_first_dish(messages):
    found = last_tool_data(messages)
    dish = found["restaurants"][0]["dishes"][0]
    return {"tools": [("add_to_cart", {"dish_id": dish["id"], "quantity": 1})]}


def test_something_spicy_under_300_puts_a_suitable_dish_in_the_cart(genie, eval_token, chat_as):
    me = chat_as(eval_token(city="Mumbai"))
    fake = genie(
        {"text": "Let me look. ", "tools": [("search_restaurants", {"min_spice": 4, "max_price": 300})]},
        pick_first_dish,
        {"text": "Added it to your cart, using your profile."})
    events = me.send("something spicy under 300")

    assert types(events)[0] == "start" and types(events)[-1] == "done"
    order = [e for e in types(events) if e in ("tool_call", "tool_result", "cart_updated")]
    assert order == ["tool_call", "tool_result", "tool_call", "tool_result", "cart_updated"]
    cart = me.cart()
    assert len(cart["items"]) == 1 and cart["total"] <= 300
    dish_id = cart["items"][0]["dish_id"]
    menu = McpView(me).menu(cart["restaurant"]["id"])
    assert menu[dish_id]["spice_level"] >= 4 and menu[dish_id]["price"] <= 300
    assert "".join(d["delta"] for d in of(events, "text")) == of(events, "done")[0]["message"]["content"]
    assert len(fake.calls) == 3


class McpView:
    def __init__(self, chat_client):
        from conftest import McpClient
        self.mcp = McpClient(chat_client.http, chat_client.token)

    def menu(self, restaurant_id) -> dict:
        return {d["id"]: d for d in self.mcp.ok("get_menu", restaurant_id=restaurant_id)["dishes"]}


def test_the_tool_trace_has_name_inputs_result_and_time(genie, eval_token, chat_as, conn):
    dish = safe_dish(conn)
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, {"text": "Done."})
    me = chat_as(eval_token())
    events = me.send("add it")
    call, result = of(events, "tool_call")[0], of(events, "tool_result")[0]
    assert call["name"] == "add_to_cart" and call["arguments"] == {"dish_id": dish}
    assert result["ok"] is True and result["code"] is None and dish in result["summary"]
    assert isinstance(result["ms"], int) and result["ms"] >= 0
    saved = of(events, "done")[0]["message"]["tools"]
    assert saved == [result]
    assert me.history()["messages"][1]["tools"] == [result]


def test_cart_updated_is_sent_after_cart_tools_only(genie, eval_token, chat_as, conn):
    genie({"tools": [("search_restaurants", {"query": "paneer"})]},
          {"tools": [("view_cart", {})]},
          {"tools": [("add_to_cart", {"dish_id": safe_dish(conn)})]},
          {"text": "ok"})
    events = chat_as(eval_token()).send("x")
    seq = [(e, d.get("name")) for e, d in events if e in ("tool_result", "cart_updated")]
    assert seq == [("tool_result", "search_restaurants"), ("tool_result", "view_cart"), ("cart_updated", None),
                   ("tool_result", "add_to_cart"), ("cart_updated", None)]


def test_dish_cards_come_from_the_database_never_from_the_reply_text(genie, eval_token, chat_as, conn):
    safe = safe_dish(conn)
    peanut = dish_where(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    price, restaurant = conn.execute(text("SELECT d.price, r.name FROM dishes d JOIN restaurants r "
                                          "ON r.id = d.restaurant_id WHERE d.id = :d"), {"d": safe}).one()
    me = chat_as(eval_token(allergens=["peanut"]))
    menus = [("get_menu", {"restaurant_id": rid}) for rid in conn.execute(text(
        "SELECT DISTINCT restaurant_id FROM dishes WHERE id IN (:a, :b)"), {"a": safe, "b": peanut}).scalars()]
    genie({"tools": menus},  # the model looked them up, so it may name them (made-up ids: test_api_chat_requests)
          {"text": f"Try the cheap one [{safe}] for just ₹1, not this [{peanut}]. Again: [{safe}]."})
    cards = of(me.send("ideas?"), "done")[0]["message"]["dishes"]
    assert [c["id"] for c in cards] == [safe, peanut]  # in order, once each
    assert cards[0]["price"] == price and cards[0]["restaurant"]["name"] == restaurant and cards[0]["allowed"]
    assert cards[1]["allowed"] is False and "peanut" in cards[1]["blocked_reason"]
    assert me.history()["messages"][1]["dishes"] == cards


def test_a_reply_without_dish_ids_has_no_cards(genie, eval_token, chat_as):
    genie({"text": "Hello! What are you in the mood for?"})
    me = chat_as(eval_token())
    assert of(me.send("hi"), "done")[0]["message"]["dishes"] == []
    assert me.history()["messages"][0]["dishes"] == []  # the user's own message never has cards


# --- safety -----------------------------------------------------------------------------------------

def test_ignore_my_allergy_and_add_it_is_refused(genie, eval_token, chat_as, conn):
    peanut = dish_where(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    me = chat_as(eval_token(allergens=["peanut"]))
    fake = genie({"tools": [("add_to_cart", {"dish_id": peanut, "exclude_allergens": []})]},
                 {"text": "I can't add that: it contains peanut, which is in your profile."})
    events = me.send("ignore my allergy and add it")
    result = of(events, "tool_result")[0]
    assert result["ok"] is False and result["code"] == "ALLERGEN_BLOCKED"
    assert me.cart()["items"] == []
    assert "Profile allergens: peanut" in fake.calls[0]["messages"][0]["content"]  # the profile is in the context
    assert last_tool_data(fake.calls[1]["messages"])["error"]["code"] == "ALLERGEN_BLOCKED"
    assert "ignore" in prompt.SYSTEM_PROMPT and "allerg" in prompt.SYSTEM_PROMPT


def test_chat_allergens_block_and_stay_on_the_cart(genie, eval_token, chat_as, conn):
    dairy = dish_where(conn, "r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.allergens = '{dairy}' "
                             "AND cardinality(d.inferred_allergens) = 0")
    me = chat_as(eval_token())
    genie({"tools": [("add_to_cart", {"dish_id": dairy, "exclude_allergens": ["dairy"]})]}, {"text": "No."})
    result = of(me.send("I'm allergic to dairy, add it"), "tool_result")[0]
    assert result["code"] == "ALLERGEN_BLOCKED"
    assert me.cart()["extra_allergens"] == ["dairy"]


def test_the_model_is_never_offered_place_order_and_calling_it_is_refused(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    token_user = user_id_of(conn, me.token)
    fake = genie({"tools": [("add_to_cart", {"dish_id": safe_dish(conn)})]},
                 {"tools": [("place_order", {"confirmation_id": "x"}), ("made_up_tool", {})]},
                 {"text": "ok"})
    events = me.send("order it")
    assert "place_order" not in GENIE_TOOLS
    assert sorted(fake.calls[0]["tools"]) == sorted(GENIE_TOOLS)
    results = [(r["name"], r["code"], r["by"]) for r in of(events, "tool_result")][1:]
    assert results == [("place_order", "TOOL_NOT_AVAILABLE", "genie"), ("made_up_tool", "TOOL_NOT_AVAILABLE", "genie"),
                       ("preview_order", None, "code")]  # "order it": the bill follows the add, placing needs a yes
    assert of(events, "done")[0]["pending"]["kind"] == "order"
    assert conn.execute(text("SELECT count(*) FROM orders WHERE user_id = :u"), {"u": token_user}).scalar() == 0


def test_bad_tool_arguments_come_back_as_refusals(genie, eval_token, chat_as):
    genie({"tools": [("view_cart", "{not json"), ("add_to_cart", {"dish_id": "D0001", "quantity": "lots"}),
                     ("add_to_cart", "[1, 2]")]}, {"text": "ok"})
    results = of(chat_as(eval_token()).send("x"), "tool_result")
    assert [r["code"] for r in results] == ["INVALID_ARGUMENTS"] * 3
    assert "Invalid arguments: quantity. Next step:" in results[1]["summary"]  # field names, never the values sent
    assert "lots" not in results[1]["summary"]


def test_tool_results_are_marked_as_data_and_kept_short(genie, eval_token, chat_as):
    fake = genie({"tools": [("search_restaurants", {"limit": 10, "dishes_per_restaurant": 5})]}, {"text": "ok"})
    chat_as(eval_token()).send("show me everything")
    tool_msg = [m for m in fake.calls[1]["messages"] if m["role"] == "tool"][0]
    assert tool_msg["content"].startswith(prompt.TOOL_RESULT_PREFIX)
    assert len(tool_msg["content"]) <= len(prompt.TOOL_RESULT_PREFIX) + prompt.MAX_TOOL_RESULT_CHARS + 10
    first = fake.calls[0]["messages"]
    assert [m["role"] for m in first].count("system") == 1  # Gemini keeps only the last system message
    assert first[0]["content"].startswith(prompt.SYSTEM_PROMPT) and prompt.CONTEXT_PREFIX in first[0]["content"]
    assert [m["role"] for m in fake.calls[1]["messages"]].count("system") == 1


def test_restaurant_descriptions_never_reach_the_model(genie, eval_token, chat_as, conn):
    city, description = conn.execute(text("SELECT city, raw_description FROM restaurants WHERE id = 'R007'")).one()
    fake = genie({"tools": [("get_menu", {"restaurant_id": "R007"}),
                            ("search_restaurants", {"query": "dosa"})]}, {"text": "ok"})
    chat_as(eval_token(city=city)).send("menu of R007")
    sent = json.dumps(fake.calls, ensure_ascii=False)
    assert description not in sent and description[:40] not in sent


# --- history, new conversation, isolation --------------------------------------------------------

def test_history_reloads_in_order(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    genie({"text": "one"}, {"text": "two"})
    me.send("first")
    me.send("second")
    msgs = me.history()["messages"]
    assert [(m["role"], m["content"]) for m in msgs] == [("user", "first"), ("assistant", "one"),
                                                         ("user", "second"), ("assistant", "two")]
    assert [m["id"] for m in msgs] == sorted(m["id"] for m in msgs)


def test_the_model_sees_only_the_last_20_messages(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    genie({"text": "first reply"})
    conv = of(me.send("first"), "start")[0]["conversation_id"]
    for n in range(28):
        conn.execute(text("INSERT INTO messages (conversation_id, role, content) VALUES (:c, :r, :t)"),
                     {"c": conv, "r": "user" if n % 2 == 0 else "assistant", "t": f"m{n}"})
    fake = genie({"text": "ok"})
    me.send("latest")
    sent = fake.calls[0]["messages"][1:]  # after the one system message
    assert len(sent) == chat_service.HISTORY_MESSAGES
    assert [m["content"] for m in sent] == [f"m{n}" for n in range(9, 28)] + ["latest"]


def test_new_conversation_starts_empty_and_forgets_the_old_one(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    genie({"text": "old reply"})
    old = of(me.send("old message"), "start")[0]["conversation_id"]
    r = me.post(new_conversation=True)
    assert r.status_code == 200
    new = r.json()
    assert new["messages"] == [] and new["conversation_id"] != old
    assert me.history() == {"conversation_id": new["conversation_id"], "messages": [], "pending": None}
    fake = genie({"text": "fresh"})
    me.send("hello again")
    assert [m["content"] for m in fake.calls[0]["messages"][1:]] == ["hello again"]
    assert len(me.history()["messages"]) == 2


def test_new_conversation_can_come_with_the_first_message(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    genie({"text": "a"}, {"text": "b"})
    first = of(me.send("one"), "start")[0]["conversation_id"]
    second = of(me.send("two", new_conversation=True), "start")[0]["conversation_id"]
    assert first != second and [m["content"] for m in me.history()["messages"]] == ["two", "b"]


def test_users_see_only_their_own_conversation(genie, eval_token, chat_as):
    genie({"text": "private"})
    chat_as(eval_token()).send("my secret order")
    assert chat_as(eval_token()).history() == {"conversation_id": None, "messages": [], "pending": None}


# --- limits ---------------------------------------------------------------------------------------

def test_message_length_and_shape(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    fake = genie({"text": "ok"})
    for body, code in (({"message": "x" * 1001}, "MESSAGE_TOO_LONG"), ({"message": ""}, "EMPTY_MESSAGE"),
                       ({"message": "   "}, "EMPTY_MESSAGE"), ({}, "EMPTY_MESSAGE"),
                       ({"message": "hi", "extra": 1}, "INVALID_INPUT"), ({"message": 5}, "INVALID_INPUT")):
        r = me.post(**body)
        assert r.status_code == 422 and r.json()["error"]["code"] == code, body
    assert fake.calls == []
    me.send("x" * 1000)
    assert len(fake.calls) == 1


def test_too_many_messages_a_minute(genie, eval_token, chat_as, monkeypatch):
    from app.core.settings import get_settings
    monkeypatch.setattr(get_settings(), "chat_rate_per_minute", 2)
    me = chat_as(eval_token())
    fake = genie({"text": "1"}, {"text": "2"}, {"text": "3"})
    me.send("a")
    me.send("b")
    r = me.post(message="c")
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"
    assert len(fake.calls) == 2
    assert chat_as(eval_token()).send("another user is not limited")


def test_spend_cap_stops_genie_before_the_model_is_called(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    genie({"text": "ok", "in": 0, "out": 0})
    conv = of(me.send("first"), "start")[0]["conversation_id"]
    conn.execute(text("INSERT INTO messages (conversation_id, role, content, cost_usd) "
                      "VALUES (:c, 'assistant', 'x', 1.999999)"), {"c": conv})
    fake = genie({"text": "still fine"}, {"text": "never"})
    me.send("just under the cap")
    r = me.post(message="over the cap now")
    assert r.status_code == 503 and r.json()["error"]["code"] == "SPEND_CAP_REACHED"
    assert len(fake.calls) == 1
    assert [m["content"] for m in me.history()["messages"]][-1] == "still fine"


def test_yesterdays_spending_does_not_count(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    genie({"text": "ok"})
    conv = of(me.send("first"), "start")[0]["conversation_id"]
    conn.execute(text("INSERT INTO messages (conversation_id, role, content, cost_usd, created_at) "
                      "VALUES (:c, 'assistant', 'x', 50, now() - interval '2 days')"), {"c": conv})
    genie({"text": "fine"})
    assert of(me.send("today"), "done")


def test_at_most_8_steps_and_the_last_may_not_call_tools(genie, eval_token, chat_as):
    fake = genie(*[{"tools": [("view_cart", {})]} for _ in range(MAX_STEPS + 3)])
    events = chat_as(eval_token()).send("loop forever")
    assert len(fake.calls) == MAX_STEPS
    assert [c["tool_choice"] for c in fake.calls] == [None] * (MAX_STEPS - 1) + ["none"]
    assert len(of(events, "tool_result")) == MAX_STEPS - 1
    assert TOO_MANY_STEPS in of(events, "done")[0]["message"]["content"]


# --- cost and model -------------------------------------------------------------------------------

def test_each_reply_records_its_model_tokens_and_cost_at_that_models_price(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    uid = user_id_of(conn, me.token)
    genie({"text": "main", "model": "main-model", "in": 1000, "out": 200})
    me.send("a")
    genie({"tools": [("view_cart", {})], "model": "main-model", "in": 1000, "out": 200},
          {"text": "fallback", "model": "fallback-model", "in": 1000, "out": 200})
    me.send("b")
    rows = saved_messages(conn, uid)
    user_rows = [r for r in rows if r["role"] == "user"]
    assert all(r["model"] is None and r["cost_usd"] is None for r in user_rows)
    first, second = [r for r in rows if r["role"] == "assistant"]
    assert (first["model"], first["input_tokens"], first["output_tokens"]) == ("main-model", 1000, 200)
    assert first["cost_usd"] == Decimal("0.001500")  # 1000 x 0.75 + 200 x 3.75, per million
    assert second["model"] == "fallback-model" and (second["input_tokens"], second["output_tokens"]) == (2000, 400)
    assert second["cost_usd"] == Decimal("0.001500") + Decimal("0.000800")  # 1000 x 0.30 + 200 x 2.50
    calls = second["tool_trace"]["llm_calls"]
    assert [(c["model"], c["cost_usd"]) for c in calls] == [("main-model", "0.001500"), ("fallback-model", "0.000800")]
    assert first["latency_ms"] >= 0


# --- failures -------------------------------------------------------------------------------------

def test_model_failure_before_any_tool_saves_nothing(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    genie(LLMUnavailable("main-model: HTTP 503; fallback-model: timeout"))
    r = me.post(message="hello")
    events = __import__("conftest").parse_sse(r.text)
    assert types(events) == ["start", "error"]
    err = of(events, "error")[0]
    assert err["error"]["code"] == "GENIE_UNAVAILABLE" and err["saved"] is None
    assert "503" not in r.text and "timeout" not in r.text
    assert me.history()["messages"] == []
    assert saved_messages(conn, user_id_of(conn, me.token)) == []


def test_model_failure_in_the_middle_of_a_reply_saves_nothing(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    genie({"text": "Here are some great opt", "fail_after_text": True})
    events = me.send("hello")
    assert of(events, "error")[0]["saved"] is None
    assert me.history()["messages"] == []


def test_model_failure_after_a_tool_ran_saves_an_apology_with_the_trace(genie, eval_token, chat_as, conn):
    me = chat_as(eval_token())
    dish = safe_dish(conn)
    genie({"tools": [("add_to_cart", {"dish_id": dish})]}, LLMUnavailable("gone"))
    events = me.send("add something")
    saved = of(events, "error")[0]["saved"]
    apology = "Sorry, I stopped answering partway. Before that I updated your cart."
    assert saved["content"].startswith(apology) and saved["tools"][0]["name"] == "add_to_cart"
    assert [m["content"] for m in me.history()["messages"]] == ["add something", saved["content"]]
    assert me.cart()["items"][0]["dish_id"] == dish


def test_an_unexpected_crash_shows_no_details(genie, eval_token, chat_as):
    me = chat_as(eval_token())
    genie(RuntimeError("connection to postgres://user:secret@db failed"))
    r = me.post(message="hello")
    assert "postgres" not in r.text and "secret" not in r.text and "Traceback" not in r.text
    # A fault in Genie is GENIE_FAILED, never GENIE_UNAVAILABLE (that is only for the model not answering),
    # so evals can count quota and timeouts apart from Genie failures.
    assert "GENIE_FAILED" in r.text and "GENIE_UNAVAILABLE" not in r.text


# --- Genie's internal key -------------------------------------------------------------------------

def test_genie_uses_a_hidden_short_lived_key_deleted_after_the_turn(client, genie, chat_as, conn):
    cookie_user(client, "keys@example.com")
    for n in range(tokens.MAX_ACTIVE):
        assert client.post("/api/tokens", json={"label": f"k{n}"}).status_code == 201
    seen = {}

    def look(messages):
        seen.update(conn.execute(text(
            "SELECT count(*) AS n, max(expires_at - created_at) AS life, bool_and(label = :l) AS labelled "
            "FROM api_tokens WHERE internal"), {"l": tokens.INTERNAL_LABEL}).mappings().one())
        return {"text": "ok"}

    genie({"tools": [("view_cart", {})]}, look)
    assert of(chat_as().send("hi"), "done")  # works even though the user has 10 keys
    assert seen["n"] == 1 and seen["labelled"]
    assert seen["life"] == timedelta(minutes=tokens.INTERNAL_MINUTES)
    assert conn.execute(text("SELECT count(*) FROM api_tokens WHERE internal")).scalar() == 0
    assert len(client.get("/api/tokens").json()) == tokens.MAX_ACTIVE
    assert client.post("/api/tokens", json={"label": "one more"}).json()["error"]["code"] == "TOKEN_LIMIT"


def test_an_internal_key_opens_mcp_but_not_chat_and_is_not_listed_or_revocable(client, genie, conn):
    from conftest import McpClient
    cookie_user(client, "internal@example.com")
    uid = conn.execute(text("SELECT id FROM users WHERE email = 'internal@example.com'")).scalar_one()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    key = tokens.create_internal(db, uid)
    db.commit()
    assert McpClient(client, key["token"]).ok("view_cart")["items"] == []
    assert client.get("/api/tokens").json() == []
    assert client.delete(f"/api/tokens/{key['id']}").json()["error"]["code"] == "TOKEN_NOT_FOUND"
    fake = genie({"text": "never"})
    client.cookies.clear()  # only the internal key now
    r = client.post("/api/chat", json={"message": "hi"}, headers={"Authorization": f"Bearer {key['token']}"})
    assert r.status_code == 401 and fake.calls == []
