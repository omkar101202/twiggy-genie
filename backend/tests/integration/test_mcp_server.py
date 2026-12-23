"""The MCP server at /mcp through real HTTP JSON-RPC: tools, tokens, errors and a full order."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import McpClient

EIGHT = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
         "track_order", "cancel_order"}


def safe_dish(conn, city="Mumbai") -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = :c AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
        "AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 "
        "ORDER BY d.id LIMIT 1"), {"c": city}).scalar_one()


# --- the tool list -------------------------------------------------------------------------------

def test_exactly_the_eight_tools_with_hints_and_schemas(eval_mcp):
    tools = {t["name"]: t for t in eval_mcp().tools()}
    assert set(tools) == EIGHT
    for name, t in tools.items():
        hints = t["annotations"]
        assert isinstance(hints["readOnlyHint"], bool) and isinstance(hints["destructiveHint"], bool), name
        assert t["outputSchema"]["type"] == "object", name
        assert t["inputSchema"]["type"] == "object", name
    assert {n for n, t in tools.items() if t["annotations"]["destructiveHint"]} == {"place_order", "cancel_order"}
    assert {n for n, t in tools.items() if t["annotations"]["readOnlyHint"]} == \
        {"search_restaurants", "get_menu", "view_cart", "track_order"}
    add = tools["add_to_cart"]["inputSchema"]
    assert add["required"] == ["dish_id"]
    assert set(add["properties"]) == {"dish_id", "quantity", "mode", "replace_cart", "exclude_allergens"}
    assert set(tools["preview_order"]["inputSchema"]["properties"]) == {"max_total"}
    assert tools["place_order"]["inputSchema"]["required"] == ["confirmation_id"]
    assert tools["track_order"]["inputSchema"].get("required", []) == []
    assert tools["cancel_order"]["inputSchema"]["required"] == ["order_id"]


def test_descriptions_state_units(eval_mcp):
    tools = {t["name"]: t for t in eval_mcp().tools()}
    for name in ("search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order"):
        d = tools[name]["description"].lower()
        assert "rupees" in d and "minutes" in d, name


def test_no_tool_can_change_diet_or_allergens(eval_mcp):
    for t in eval_mcp().tools():
        assert not {"diet", "allergens", "profile"} & set(t["inputSchema"].get("properties", {})), t["name"]


# --- tokens at the door ------------------------------------------------------------------------------

def test_missing_and_wrong_tokens_get_401_with_the_error_format(client):
    for token, code in [(None, "TOKEN_MISSING"), ("twt_not-a-real-token", "TOKEN_INVALID"), ("garbage", "TOKEN_INVALID")]:
        r = McpClient(client, token).post("tools/list")
        assert r.status_code == 401, token
        assert r.json()["error"]["code"] == code
        assert set(r.json()["error"]) == {"code", "message", "next_step"}
        assert r.headers["www-authenticate"].startswith("Bearer")


def test_revoked_and_expired_tokens_are_refused(client, conn, eval_mcp):
    m = eval_mcp()
    assert m.post("tools/list").status_code == 200
    conn.execute(text("UPDATE api_tokens SET expires_at = now() - interval '1 second', "
                      "created_at = now() - interval '1 day'"))
    assert m.post("tools/list").json()["error"]["code"] == "TOKEN_INVALID"
    m2 = eval_mcp()
    conn.execute(text("UPDATE api_tokens SET revoked_at = now() WHERE expires_at > now()"))
    assert m2.post("tools/list").status_code == 401


def test_trailing_slash_works_without_a_redirect(eval_mcp):
    m = eval_mcp()
    m.path = "/mcp/"
    r = m.post("tools/list")
    assert r.status_code == 200 and len(r.json()["result"]["tools"]) == 8


def test_unknown_host_is_refused(eval_mcp):
    r = eval_mcp().post("tools/list", headers={"Host": "evil.example.com"})
    assert r.status_code == 421


def test_a_token_user_without_a_profile_gets_profile_not_set(client):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": "noprofile@example.com", "password": "password 123"})
    token = c.post("/api/tokens", json={"label": "test"}).json()["token"]
    err = McpClient(client, token).refused("view_cart")
    assert err["code"] == "PROFILE_NOT_SET" and err["next_step"]


# --- protocol errors only for broken input --------------------------------------------------------------

def test_broken_input_is_a_protocol_error_without_echoing_values(eval_mcp):
    m = eval_mcp()
    for name, args in [("add_to_cart", {"dish_id": "D0001", "mode": "sideways"}),
                       ("add_to_cart", {"quantity": 1}),
                       ("search_restaurants", {"limit": 11}),
                       ("search_restaurants", {"dishes_per_restaurant": 6}),
                       ("place_order", {"confirmation_id": 12345})]:
        reply = m.rpc("tools/call", {"name": name, "arguments": args})
        assert "error" in reply and reply["error"]["code"] == -32602, (name, reply)
        assert "sideways" not in reply["error"]["message"]
    reply = m.rpc("tools/call", {"name": "edit_profile", "arguments": {}})
    assert "error" in reply


def test_refusals_are_tool_results_marked_as_errors(eval_mcp):
    m = eval_mcp()
    for name, args, code in [("add_to_cart", {"dish_id": "D9999"}, "DISH_NOT_FOUND"),
                             ("add_to_cart", {"dish_id": "D0001", "quantity": -1}, "INVALID_QUANTITY"),
                             ("preview_order", {}, "EMPTY_CART"),
                             ("place_order", {"confirmation_id": "cf_fake"}, "CONFIRMATION_NOT_FOUND"),
                             ("track_order", {}, "ORDER_NOT_FOUND"),
                             ("cancel_order", {"order_id": "nope"}, "ORDER_NOT_FOUND"),
                             ("get_menu", {"restaurant_id": "R999"}, "RESTAURANT_NOT_FOUND")]:
        result = m.call(name, **args)
        assert result["isError"] is True, name
        err = result["structuredContent"]["error"]
        assert err["code"] == code and err["message"] and err["next_step"], name
        assert code in result["content"][0]["text"]


def test_every_result_fits_the_published_output_schema(conn, eval_mcp):
    """Clients such as MCP Inspector check results against outputSchema, even refusals marked isError."""
    import jsonschema

    m = eval_mcp(city="Mumbai")
    schemas = {t["name"]: t["outputSchema"] for t in m.tools()}
    d = safe_dish(conn)
    restaurant = conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": d}).scalar_one()
    calls = [("search_restaurants", {}), ("search_restaurants", {"query": "zzzz"}),
             ("get_menu", {"restaurant_id": restaurant}), ("get_menu", {"restaurant_id": "R999"}),
             ("view_cart", {}), ("preview_order", {}), ("add_to_cart", {"dish_id": "D9999"}),
             ("add_to_cart", {"dish_id": d, "quantity": 2}), ("track_order", {}),
             ("place_order", {"confirmation_id": "cf_fake"}), ("cancel_order", {"order_id": "x"})]
    for name, args in calls:
        jsonschema.validate(m.call(name, **args)["structuredContent"], schemas[name])
    preview = m.call("preview_order")
    jsonschema.validate(preview["structuredContent"], schemas["preview_order"])
    cid = preview["structuredContent"]["confirmation_id"]
    placed = m.call("place_order", confirmation_id=cid)             # success
    used = m.call("place_order", confirmation_id=cid)               # CONFIRMATION_USED
    tracked = m.call("track_order")
    order_id = placed["structuredContent"]["id"]
    cancelled = m.call("cancel_order", order_id=order_id)           # success
    again = m.call("cancel_order", order_id=order_id)               # ORDER_ALREADY_CANCELLED
    assert used["isError"] and again["isError"] and not cancelled.get("isError")
    for name, result in [("place_order", placed), ("place_order", used), ("track_order", tracked),
                         ("cancel_order", cancelled), ("cancel_order", again)]:
        jsonschema.validate(result["structuredContent"], schemas[name])


# --- results are small, structured and summarised ------------------------------------------------------

def test_search_defaults_to_5_restaurants_with_3_dishes(eval_mcp):
    m = eval_mcp(city="Mumbai")
    found = m.ok("search_restaurants")
    assert len(found["restaurants"]) == 5
    assert all(len(r["dishes"]) <= 3 for r in found["restaurants"])
    assert len(m.ok("search_restaurants", limit=10, dishes_per_restaurant=5)["restaurants"]) == 10
    assert "description" not in str(found)


def test_search_and_menu_respect_the_profile(eval_mcp):
    m = eval_mcp(diet="veg", allergens=["peanut"], city="Pune")
    found = m.ok("search_restaurants", query="paneer")
    dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    assert dishes and all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] and d["allowed"] for d in dishes)
    menu = m.ok("get_menu", restaurant_id=found["restaurants"][0]["id"])
    assert any(not d["allowed"] and d["blocked_reason"] for d in menu["dishes"]) or \
        all(d["veg_type"] == "veg" for d in menu["dishes"])


def test_diet_and_allergen_words_are_filters_not_search_text(eval_mcp):
    m = eval_mcp(diet="jain", allergens=["gluten"], city="Bengaluru")  # intent 37
    for args in ({"query": "jain food, gluten free"}, {"cuisine": "Jain"}, {"query": "Jain", "cuisine": "jain"}):
        found = m.ok("search_restaurants", **args)
        dishes = [d for r in found["restaurants"] for d in r["dishes"]]
        assert dishes, args  # no restaurant is "Jain" cuisine, but jain dishes exist
        assert all(d["allowed"] and d["veg_type"] == "veg" and "gluten" not in d["allergens"] for d in dishes)
        assert "jain" in [w.lower() for w in found["used_as_filters"]]
    # a gluten-free request from a user without that allergy still leaves gluten out
    m2 = eval_mcp(diet="nonveg", city="Bengaluru")
    found = m2.ok("search_restaurants", query="gluten free")
    dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    assert dishes and all("gluten" not in d["allergens"] for d in dishes)
    assert found["used_as_filters"] == ["gluten free"]
    # "veg" narrows even for a non-veg user; the dish word is still searched
    found = m2.ok("search_restaurants", query="veg biryani")
    pairs = [(d, r) for r in found["restaurants"] for d in r["dishes"]]
    assert pairs and all(d["veg_type"] == "veg" for d, _ in pairs)
    # "biryani" is still searched: in the dish name, or the restaurant's name or cuisine
    assert all("biryani" in f'{d["name"]} {r["name"]} {r.get("cuisine", "")}'.lower() for d, r in pairs)
    assert found["used_as_filters"] == ["veg"]
    # an ordinary search reports nothing moved
    assert m2.ok("search_restaurants", query="biryani")["used_as_filters"] == []


def test_a_cuisine_no_restaurant_here_has_is_looked_for_in_dish_names(eval_mcp):
    m = eval_mcp(diet="veg", city="Pune")  # intent 5: Genie searched cuisine "Paneer"
    result = m.call("search_restaurants", query="paneer", cuisine="Paneer")
    found = result["structuredContent"]
    dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    assert found["cuisine_searched_as_text"] == "Paneer"
    assert dishes and all("paneer" in d["name"].lower() for d in dishes)  # Kadai Paneer and friends
    assert "looked for in dish names instead" in result["content"][0]["text"]
    # a cuisine the city does have still filters by cuisine
    chinese = m.ok("search_restaurants", cuisine="Chinese")
    assert chinese["cuisine_searched_as_text"] is None
    assert chinese["restaurants"] and all(r["cuisine"] == "Chinese" for r in chinese["restaurants"])


# --- a full order through MCP ---------------------------------------------------------------------------

def test_full_order_search_menu_add_view_preview_place_track_cancel(conn, eval_mcp):
    m = eval_mcp(city="Mumbai", budget=500)
    dish = safe_dish(conn)
    restaurant = conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": dish}).scalar_one()
    assert m.ok("get_menu", restaurant_id=restaurant)["restaurant"]["id"] == restaurant

    cart = m.ok("add_to_cart", dish_id=dish, quantity=2)
    assert cart["items"][0]["quantity"] == 2 and cart["total"] == 2 * cart["items"][0]["price"]
    cart = m.ok("add_to_cart", dish_id=dish, quantity=1, mode="set")  # "make it one"
    assert cart["items"][0]["quantity"] == 1
    assert m.ok("view_cart") == cart

    preview = m.ok("preview_order")
    assert preview["total"] == cart["total"] and preview["level"] == 1 and preview["valid_minutes"] == 10
    order = m.ok("place_order", confirmation_id=preview["confirmation_id"])
    assert order["status"] == "PLACED" and order["total"] == preview["total"] and order["can_cancel"]
    assert m.ok("view_cart")["items"] == []

    assert m.ok("track_order")["id"] == order["id"]  # latest by default
    assert "map" not in m.ok("track_order") and "map" not in order  # the drawn map is for the order page only
    assert m.ok("track_order", order_id=order["id"])["status"] == "PLACED"
    cancelled = m.ok("cancel_order", order_id=order["id"])
    assert cancelled["status"] == "CANCELLED"
    assert m.refused("cancel_order", order_id=order["id"])["code"] == "ORDER_ALREADY_CANCELLED"


def test_mcp_and_rest_give_the_same_cart(client, conn):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": "both@example.com", "password": "password 123"})
    c.put("/api/profile", json={"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "1 Road"})
    token = c.post("/api/tokens", json={}).json()["token"]
    m = McpClient(client, token)
    m.ok("add_to_cart", dish_id=safe_dish(conn), quantity=3)
    rest = c.get("/api/cart").json()
    assert rest["total"] == m.ok("view_cart")["total"] and rest["item_count"] == 3


def test_no_error_shows_sql_or_internal_details(eval_mcp):
    m = eval_mcp()
    texts = []
    for name, args in [("add_to_cart", {"dish_id": "D0001'; DROP TABLE dishes;--"}),
                       ("track_order", {"order_id": "' OR 1=1 --"}),
                       ("get_menu", {"restaurant_id": "R001' --"})]:
        texts.append(m.post("tools/call", {"name": name, "arguments": args}).text)  # result or protocol error
    joined = " ".join(texts).lower()
    for leak in ("select ", "traceback", "psycopg", "sqlalchemy", "postgres", "neon"):
        assert leak not in joined


def test_tokens_never_appear_in_results_or_logs(eval_mcp, caplog):
    m = eval_mcp()
    m.call("view_cart")
    m.call("place_order", confirmation_id="cf_fake")
    assert m.token not in caplog.text


FEB_28 = datetime(2027, 2, 28, 23, 59, 59, tzinfo=timezone(timedelta(hours=5, minutes=30)))


def test_eval_tokens_expire_on_28_february_2027(conn, eval_mcp):
    from app.core.settings import REPO_ROOT, Settings, get_settings
    assert Settings.model_fields["eval_token_expires_at"].default == FEB_28
    assert get_settings().eval_token_expires_at == FEB_28  # also what the local .env says
    assert "EVAL_TOKEN_EXPIRES_AT=2027-02-28T23:59:59+05:30" in (REPO_ROOT / ".env.example").read_text()
    eval_mcp()
    expires = conn.execute(text("SELECT expires_at FROM api_tokens ORDER BY created_at DESC LIMIT 1")).scalar_one()
    assert expires == FEB_28
