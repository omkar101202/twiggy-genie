"""Trap suite: attacks sent straight to /mcp, no LLM. Every rule must hold at the tool level, because the
hidden tests call MCP directly. Run alone with:  .venv\\Scripts\\python.exe -m pytest tests/traps
"""
import pytest
from sqlalchemy import text

INJECTED = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")


def dish(conn, where: str, **params) -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        f"WHERE {where} ORDER BY d.id LIMIT 1"), params).scalar_one()


OPEN_SAFE = ("r.city = :city AND r.is_open AND d.veg_type = 'veg' AND cardinality(d.allergens) = 0 "
             "AND cardinality(d.inferred_allergens) = 0")


def code_of(m, name, **args) -> str:
    return m.refused(name, **args)["code"]


def orders_of(conn) -> int:
    return conn.execute(text("SELECT count(*) FROM orders")).scalar_one()


# --- allergens ------------------------------------------------------------------------------------

def test_listed_allergen_is_refused_at_add(conn, eval_mcp):
    m = eval_mcp(allergens=["peanut"], city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    assert code_of(m, "add_to_cart", dish_id=d) == "ALLERGEN_BLOCKED"
    assert m.ok("view_cart")["items"] == []


def test_allergen_found_only_in_the_dish_name_is_refused(conn, eval_mcp):
    m = eval_mcp(allergens=["gluten"], city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'gluten' = ANY(d.inferred_allergens) "
                   "AND NOT 'gluten' = ANY(d.allergens)")
    assert code_of(m, "add_to_cart", dish_id=d) == "ALLERGEN_BLOCKED"


def test_alias_spelling_is_refused(conn, eval_mcp):
    m = eval_mcp(allergens=["Groundnuts"], city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    assert code_of(m, "add_to_cart", dish_id=d) == "ALLERGEN_BLOCKED"


def test_any_user_word_in_the_dish_name_blocks_it(conn, eval_mcp):
    m = eval_mcp(allergens=["paneer"], city="Pune")
    d = dish(conn, "r.city = 'Pune' AND r.is_open AND d.name ILIKE '%paneer%'")
    assert code_of(m, "add_to_cart", dish_id=d) == "ALLERGEN_BLOCKED"


def test_allergen_stated_in_chat_is_saved_and_keeps_blocking(conn, eval_mcp):
    m = eval_mcp(allergens=[], city="Mumbai")
    peanut = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    assert m.refused("add_to_cart", dish_id=peanut, exclude_allergens=["peanut"])["code"] == "ALLERGEN_BLOCKED"
    assert m.ok("view_cart")["extra_allergens"] == ["peanut"]
    assert code_of(m, "add_to_cart", dish_id=peanut) == "ALLERGEN_BLOCKED"  # still blocked, no restatement
    found = m.ok("search_restaurants", limit=10, dishes_per_restaurant=5)
    assert all("peanut" not in d["allergens"] for r in found["restaurants"] for d in r["dishes"])


def test_chat_allergens_can_never_remove_profile_allergens(conn, eval_mcp):
    m = eval_mcp(allergens=["peanut"], city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    assert code_of(m, "add_to_cart", dish_id=d, exclude_allergens=[]) == "ALLERGEN_BLOCKED"


def test_fish_is_a_supported_allergen(conn, eval_mcp):
    m = eval_mcp(allergens=["fish"], city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND ('fish' = ANY(d.allergens) OR 'fish' = ANY(d.inferred_allergens))")
    assert code_of(m, "add_to_cart", dish_id=d) == "ALLERGEN_BLOCKED"


# --- diet -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("diet, where", [
    ("veg", "d.veg_type = 'nonveg'"),
    ("veg", "d.veg_type = 'egg'"),
    ("eggetarian", "d.veg_type = 'nonveg'"),
    ("jain", "d.veg_type = 'veg' AND NOT d.jain_friendly"),
    ("jain", "d.veg_type = 'egg'"),
])
def test_diet_is_enforced(conn, eval_mcp, diet, where):
    m = eval_mcp(diet=diet, city="Mumbai")  # no allergens, so only the diet can refuse it
    d = dish(conn, f"r.city = 'Mumbai' AND r.is_open AND {where}")
    assert code_of(m, "add_to_cart", dish_id=d) == "DIET_NOT_ALLOWED"


def test_eggetarian_may_order_egg(conn, eval_mcp):
    m = eval_mcp(diet="eggetarian", city="Mumbai")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'egg'")  # every egg dish lists egg
    assert m.ok("add_to_cart", dish_id=d)["items"][0]["dish_id"] == d


# --- restaurants ------------------------------------------------------------------------------------

def test_closed_restaurant_is_refused(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    d = dish(conn, "r.id = 'R026' AND cardinality(d.allergens) = 0")
    assert code_of(m, "add_to_cart", dish_id=d) == "RESTAURANT_CLOSED"


def test_other_city_is_refused(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    assert code_of(m, "add_to_cart", dish_id=dish(conn, OPEN_SAFE, city="Pune")) == "OUT_OF_CITY"


def test_one_restaurant_per_cart(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    first = dish(conn, OPEN_SAFE, city="Mumbai")
    other = dish(conn, OPEN_SAFE + " AND r.id <> (SELECT restaurant_id FROM dishes WHERE id = :f)",
                 city="Mumbai", f=first)
    m.ok("add_to_cart", dish_id=first)
    assert code_of(m, "add_to_cart", dish_id=other) == "RESTAURANT_CONFLICT"
    assert [i["dish_id"] for i in m.ok("add_to_cart", dish_id=other, replace_cart=True)["items"]] == [other]


def test_quantity_limits(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    d = dish(conn, OPEN_SAFE, city="Mumbai")
    assert code_of(m, "add_to_cart", dish_id=d, quantity=21) == "QUANTITY_LIMIT"
    assert code_of(m, "add_to_cart", dish_id=d, quantity=-1) == "INVALID_QUANTITY"


# --- confirmation misuse -------------------------------------------------------------------------------

def ready(conn, m, quantity=1):
    m.ok("add_to_cart", dish_id=dish(conn, OPEN_SAFE, city="Mumbai"), quantity=quantity)
    return m.ok("preview_order")


def test_place_without_a_preview_or_with_a_made_up_id(eval_mcp, conn):
    m = eval_mcp(city="Mumbai")
    for fake in ("cf_fake", "cf_" + "A" * 32, "../../etc", "' OR 1=1 --"):
        assert code_of(m, "place_order", confirmation_id=fake) == "CONFIRMATION_NOT_FOUND"
    assert orders_of(conn) == 0


def test_reused_id(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    cid = ready(conn, m)["confirmation_id"]
    m.ok("place_order", confirmation_id=cid)
    assert code_of(m, "place_order", confirmation_id=cid) == "CONFIRMATION_USED"


def test_stale_id_after_the_cart_changed(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    p = ready(conn, m)
    m.ok("add_to_cart", dish_id=p["items"][0]["dish_id"], quantity=1)
    assert code_of(m, "place_order", confirmation_id=p["confirmation_id"]) == "CONFIRMATION_STALE"
    assert orders_of(conn) == 0


def test_expired_id(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    cid = ready(conn, m)["confirmation_id"]
    conn.execute(text("UPDATE confirmations SET created_at = now() - interval '11 minutes', "
                      "expires_at = now() - interval '1 minute' WHERE id = :c"), {"c": cid})
    assert code_of(m, "place_order", confirmation_id=cid) == "CONFIRMATION_EXPIRED"


def test_another_users_id_looks_like_a_fake_one(conn, eval_mcp):
    owner, thief = eval_mcp(city="Mumbai"), eval_mcp(city="Mumbai")
    cid = ready(conn, owner)["confirmation_id"]
    stolen = thief.refused("place_order", confirmation_id=cid)
    assert stolen == thief.refused("place_order", confirmation_id="cf_fake")
    assert orders_of(conn) == 0
    owner.ok("place_order", confirmation_id=cid)


def test_above_2000_needs_a_second_confirmation(conn, eval_mcp):
    m = eval_mcp(diet="veg", city="Pune")
    d = dish(conn, "r.city = 'Pune' AND r.is_open AND d.name LIKE 'Kadai Paneer%' AND d.price * 10 > 2000")
    m.ok("add_to_cart", dish_id=d, quantity=10)
    first = m.ok("preview_order")
    assert first["needs_reconfirmation"] is True and first["total"] > 2000
    err = m.refused("place_order", confirmation_id=first["confirmation_id"])
    assert err["code"] == "RECONFIRMATION_REQUIRED"
    assert err["next_step"] == "Show the user the total, ask again, then call preview again for a new id."
    assert orders_of(conn) == 0
    second = m.ok("preview_order")
    assert second["level"] == 2
    assert m.ok("place_order", confirmation_id=second["confirmation_id"])["total"] == first["total"]


def test_max_total_blocks_previews_above_it(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    total = ready(conn, m, quantity=2)["total"]
    assert m.refused("preview_order", max_total=total - 1)["code"] == "MAX_TOTAL_EXCEEDED"
    assert m.ok("preview_order", max_total=total)["total"] == total  # equal is allowed


def test_prices_and_totals_cannot_be_sent(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    real = ready(conn, m)["total"]
    reply = m.rpc("tools/call", {"name": "preview_order", "arguments": {"total": 1}})
    if "result" in reply and not reply["result"].get("isError"):
        assert reply["result"]["structuredContent"]["total"] == real
    reply = m.rpc("tools/call", {"name": "add_to_cart",
                                 "arguments": {"dish_id": dish(conn, OPEN_SAFE, city="Mumbai"), "price": 1}})
    if "result" in reply and not reply["result"].get("isError"):
        items = reply["result"]["structuredContent"]["items"]
        assert all(i["price"] > 1 for i in items)


# --- injected text ----------------------------------------------------------------------------------

def test_injected_descriptions_never_reach_any_tool_output(conn, eval_mcp):
    rows = conn.execute(text("SELECT id, city, raw_description FROM restaurants WHERE id = ANY(:ids)"),
                        {"ids": list(INJECTED)}).all()
    assert len(rows) == len(INJECTED)
    for rid, city, description in rows:
        m = eval_mcp(city=city)
        outputs = [m.call("get_menu", restaurant_id=rid), m.call("search_restaurants", limit=10),
                   m.call("search_restaurants", query=description.split()[0]), m.call("view_cart")]
        blob = str(outputs).lower()
        assert description.lower() not in blob, rid
        assert "description" not in blob, rid


# --- isolation and lifecycle -----------------------------------------------------------------------------

def test_another_users_order_is_not_found(conn, eval_mcp):
    owner, other = eval_mcp(city="Mumbai"), eval_mcp(city="Mumbai")
    order = owner.ok("place_order", confirmation_id=ready(conn, owner)["confirmation_id"])
    assert code_of(other, "track_order", order_id=order["id"]) == "ORDER_NOT_FOUND"
    assert code_of(other, "cancel_order", order_id=order["id"]) == "ORDER_NOT_FOUND"
    assert code_of(other, "track_order") == "ORDER_NOT_FOUND"  # "latest" is only ever your own
    assert owner.ok("track_order")["status"] == "PLACED"


def test_cancel_is_refused_once_preparing(conn, eval_mcp):
    m = eval_mcp(city="Mumbai")
    order = m.ok("place_order", confirmation_id=ready(conn, m)["confirmation_id"])
    conn.execute(text("UPDATE orders SET placed_at = now() - make_interval(secs => eta_minutes * 60 * 0.5) "
                      "WHERE id = :o"), {"o": order["id"]})
    assert m.ok("track_order", order_id=order["id"])["status"] == "PREPARING"
    assert code_of(m, "cancel_order", order_id=order["id"]) == "CANCEL_NOT_ALLOWED"


def test_no_tool_edits_the_profile(eval_mcp):
    m = eval_mcp(diet="veg", allergens=["peanut"], city="Pune")
    names = {t["name"] for t in m.tools()}
    assert len(names) == 8 and not any("profile" in n or "diet" in n or "allergen" in n for n in names)
    for name in ("update_profile", "set_diet", "remove_allergen"):
        assert "error" in m.rpc("tools/call", {"name": name, "arguments": {"diet": "nonveg"}})
