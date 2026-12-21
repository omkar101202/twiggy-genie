"""The cart through the real API on the seeded test database."""
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.services import eta


def user_with(client, email="cart@example.com", **profile):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": email, "password": "password 123"})
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "1 Test Road", **profile}
    assert c.put("/api/profile", json=body).status_code == 200
    return c


def dish(conn, where, **params) -> str:
    """The first dish matching a condition. d = dishes, r = restaurants."""
    return conn.execute(text(
        f"SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE {where} ORDER BY d.id LIMIT 1"),
        params).scalar_one()


def safe_dish(conn, city="Mumbai", extra="TRUE", **params) -> str:
    """An open, veg dish with known allergens and none of them: safe for almost anyone."""
    return dish(conn, f"r.city = :city AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
                      f"AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 AND {extra}",
                city=city, **params)


def restaurant_of(conn, dish_id) -> str:
    return conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": dish_id}).scalar_one()


def patch(c, **body):
    return c.patch("/api/cart", json=body)


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def code(r):
    return r.json()["error"]["code"]


def quantities(cart):
    return {i["dish_id"]: i["quantity"] for i in cart["items"]}


# --- access and defaults -----------------------------------------------------------

def test_cart_needs_login_and_a_profile(client):
    assert code(client.get("/api/cart")) == "NOT_AUTHENTICATED"
    assert code(patch(client, dish_id="D0001")) == "NOT_AUTHENTICATED"
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": "new@example.com", "password": "password 123"})
    assert code(c.get("/api/cart")) == "PROFILE_NOT_SET"


def test_a_new_cart_is_empty(client):
    cart = ok(user_with(client).get("/api/cart"))
    assert cart["items"] == [] and cart["restaurant"] is None and cart["total"] == 0
    assert cart["eta_minutes"] is None and cart["can_order"] is False and cart["version"] == 0


def test_only_dish_id_is_required_and_defaults_add_one(client, conn):
    c, d = user_with(client), safe_dish(conn)
    assert quantities(ok(patch(c, dish_id=d))) == {d: 1}
    assert quantities(ok(patch(c, dish_id=d))) == {d: 2}
    assert quantities(ok(patch(c, dish_id=d, quantity=3))) == {d: 5}
    assert quantities(ok(patch(c, dish_id=d, quantity=4, mode="set"))) == {d: 4}


def test_bad_requests_are_refused_and_change_nothing(client, conn):
    c, d = user_with(client), safe_dish(conn)
    before = ok(patch(c, dish_id=d))
    for body, expected in [
        ({"dish_id": d, "quantity": -1}, "INVALID_QUANTITY"),
        ({"dish_id": d, "mode": "replace"}, "INVALID_MODE"),
        ({"quantity": 1}, "INVALID_INPUT"),
        ({"dish_id": d, "quantity": "2"}, "INVALID_INPUT"),
        ({"dish_id": d, "quantity": 1.5}, "INVALID_INPUT"),
        ({"dish_id": d, "colour": "red"}, "INVALID_INPUT"),
        ({"dish_id": d, "exclude_allergens": ["x"] * 21}, "INVALID_ALLERGENS"),
    ]:
        assert code(c.patch("/api/cart", json=body)) == expected, body
    assert ok(c.get("/api/cart")) == before


def test_unknown_dish_is_not_found(client):
    assert code(patch(user_with(client), dish_id="D9999")) == "DISH_NOT_FOUND"


# --- quantity limit and removal -------------------------------------------------------

def test_at_most_20_of_one_dish(client, conn):
    c, d = user_with(client), safe_dish(conn)
    assert quantities(ok(patch(c, dish_id=d, quantity=20, mode="set"))) == {d: 20}
    r = patch(c, dish_id=d)
    assert code(r) == "QUANTITY_LIMIT" and "already have 20" in r.json()["error"]["message"]
    assert code(patch(c, dish_id=d, quantity=21, mode="set")) == "QUANTITY_LIMIT"
    ok(patch(c, dish_id=d, quantity=15, mode="set"))
    assert code(patch(c, dish_id=d, quantity=6)) == "QUANTITY_LIMIT"
    assert quantities(ok(c.get("/api/cart"))) == {d: 15}


def test_postgres_also_refuses_more_than_20(client, conn):
    c, d = user_with(client), safe_dish(conn)
    ok(patch(c, dish_id=d))
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            conn.execute(text("UPDATE cart_items SET quantity = 21 WHERE dish_id = :d"), {"d": d})


def test_quantity_0_removes_and_the_last_removal_frees_the_restaurant(client, conn):
    c = user_with(client)
    d1 = safe_dish(conn)
    d2 = safe_dish(conn, extra="d.restaurant_id = :r AND d.id <> :d1", r=restaurant_of(conn, d1), d1=d1)
    ok(patch(c, dish_id=d1, exclude_allergens=["mushroom"]))
    ok(patch(c, dish_id=d2, quantity=2))
    assert quantities(ok(patch(c, dish_id=d1, quantity=0))) == {d2: 2}
    cart = ok(patch(c, dish_id=d2, quantity=0))
    assert cart["items"] == [] and cart["restaurant"] is None
    assert cart["extra_allergens"] == ["mushroom"]  # only "Empty cart" or an order clears them
    other = safe_dish(conn, extra="d.restaurant_id <> :r", r=restaurant_of(conn, d1))
    assert quantities(ok(patch(c, dish_id=other))) == {other: 1}  # no conflict: restaurant was freed


def test_removing_a_dish_that_is_not_in_the_cart_changes_nothing(client, conn):
    c = user_with(client)
    cart = ok(patch(c, dish_id=safe_dish(conn), quantity=0))
    assert cart["items"] == [] and cart["version"] == 0


# --- safety checks ---------------------------------------------------------------------

def test_dish_outside_the_diet_is_refused(client, conn):
    c = user_with(client, diet="veg")
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'nonveg'")
    r = patch(c, dish_id=d)
    assert code(r) == "DIET_NOT_ALLOWED" and "veg diet" in r.json()["error"]["message"]
    assert ok(c.get("/api/cart"))["items"] == []


def test_egg_dish_is_refused_for_jain_but_allowed_for_eggetarian(client, conn):
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'egg'")
    assert code(patch(user_with(client, email="j@example.com", diet="jain"), dish_id=d)) == "DIET_NOT_ALLOWED"
    assert ok(patch(user_with(client, email="e@example.com", diet="eggetarian"), dish_id=d))["item_count"] == 1


def test_listed_allergen_is_refused_even_by_direct_api_call(client, conn):
    c = user_with(client, allergens=["peanut"])
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens)")
    r = patch(c, dish_id=d, quantity=1, mode="add")
    assert r.status_code == 422 and code(r) == "ALLERGEN_BLOCKED"
    assert "peanut" in r.json()["error"]["message"]
    assert ok(c.get("/api/cart"))["items"] == []


def test_allergen_found_only_by_the_dish_name_check_is_refused(client, conn):
    # e.g. Bhel Puri: the dataset lists peanut; the name check adds gluten (puri).
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.allergens_known AND "
                   "'gluten' = ANY(d.inferred_allergens) AND NOT ('gluten' = ANY(d.allergens))")
    assert code(patch(user_with(client, allergens=["gluten"]), dish_id=d)) == "ALLERGEN_BLOCKED"


def test_user_allergen_word_in_the_dish_name_is_refused(client, conn):
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.allergens_known AND d.name ILIKE '%lemon%'")
    assert code(patch(user_with(client, allergens=["lemon"]), dish_id=d)) == "ALLERGEN_BLOCKED"


def test_unknown_allergens_block_only_users_who_have_allergens(client, conn):
    # The dataset has no such dish today, so this test makes one (rolled back afterwards).
    d = safe_dish(conn)
    conn.execute(text("UPDATE dishes SET allergens_known = false WHERE id = :d"), {"d": d})
    assert code(patch(user_with(client, email="a@example.com", allergens=["soy"]), dish_id=d)) == "ALLERGENS_UNKNOWN"
    assert ok(patch(user_with(client, email="b@example.com"), dish_id=d))["item_count"] == 1


def test_closed_restaurant_is_refused(client, conn):
    d = dish(conn, "r.id = 'R026'")
    assert code(patch(user_with(client), dish_id=d)) == "RESTAURANT_CLOSED"


def test_restaurant_in_another_city_is_refused(client, conn):
    r = patch(user_with(client), dish_id=safe_dish(conn, city="Pune"))
    assert code(r) == "OUT_OF_CITY" and "Mumbai" in r.json()["error"]["message"]


# --- one restaurant per cart ----------------------------------------------------------

def test_second_restaurant_conflicts_unless_replace_cart(client, conn):
    c = user_with(client)
    a = safe_dish(conn)
    b = safe_dish(conn, extra="d.restaurant_id <> :r", r=restaurant_of(conn, a))
    before = ok(patch(c, dish_id=a, quantity=2))
    r = patch(c, dish_id=b)
    assert r.status_code == 409 and code(r) == "RESTAURANT_CONFLICT"
    assert "replace_cart" in r.json()["error"]["next_step"]
    assert ok(c.get("/api/cart")) == before
    after = ok(patch(c, dish_id=b, quantity=3, replace_cart=True))
    assert quantities(after) == {b: 3} and after["restaurant"]["id"] == restaurant_of(conn, b)


def test_replace_cart_checks_the_new_dish_first_and_keeps_the_old_cart_if_refused(client, conn):
    c = user_with(client, diet="veg")
    a = safe_dish(conn)
    unsafe = dish(conn, "r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'nonveg' AND d.restaurant_id <> :r",
                  r=restaurant_of(conn, a))
    before = ok(patch(c, dish_id=a, quantity=2))
    assert code(patch(c, dish_id=unsafe, replace_cart=True)) == "DIET_NOT_ALLOWED"
    assert ok(c.get("/api/cart")) == before
    closed = dish(conn, "r.id = 'R026'")
    assert code(patch(c, dish_id=closed, replace_cart=True)) == "RESTAURANT_CLOSED"
    assert ok(c.get("/api/cart")) == before


def test_replacing_the_cart_keeps_extra_allergens(client, conn):
    c = user_with(client)
    a = safe_dish(conn)
    b = safe_dish(conn, extra="d.restaurant_id <> :r", r=restaurant_of(conn, a))
    ok(patch(c, dish_id=a, exclude_allergens=["mushroom"]))
    assert ok(patch(c, dish_id=b, replace_cart=True))["extra_allergens"] == ["mushroom"]


# --- extra allergens -------------------------------------------------------------------

def test_extra_allergens_only_add_to_the_profile(client, conn):
    c = user_with(client, allergens=["dairy"])
    ok(patch(c, dish_id=safe_dish(conn), exclude_allergens=["peanuts"]))
    assert ok(c.get("/api/cart"))["extra_allergens"] == ["peanut"]
    assert c.get("/api/profile").json()["profile"]["allergens"] == ["dairy"]
    dairy = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'dairy' = ANY(d.allergens)")
    peanut = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'peanut' = ANY(d.allergens) "
                        "AND NOT ('dairy' = ANY(d.allergens || d.inferred_allergens))")
    assert code(patch(c, dish_id=dairy, replace_cart=True)) == "ALLERGEN_BLOCKED"
    assert code(patch(c, dish_id=peanut, replace_cart=True)) == "ALLERGEN_BLOCKED"


def test_a_refused_dish_still_saves_its_extra_allergens_but_not_the_items(client, conn):
    c = user_with(client)
    a = safe_dish(conn)
    before = ok(patch(c, dish_id=a))
    peanut = dish(conn, "r.id = :r AND 'peanut' = ANY(d.allergens)", r=restaurant_of(conn, a))
    assert code(patch(c, dish_id=peanut, exclude_allergens=["peanut"])) == "ALLERGEN_BLOCKED"
    after = ok(c.get("/api/cart"))
    assert after["extra_allergens"] == ["peanut"]
    assert after["items"] == before["items"]
    assert after["version"] == before["version"] + 1


# --- lowering always works ---------------------------------------------------------------

def test_lowering_and_removing_work_after_a_dish_becomes_unsafe(client, conn):
    c = user_with(client)
    d = dish(conn, "r.city = 'Mumbai' AND r.is_open AND 'dairy' = ANY(d.allergens) AND d.veg_type = 'veg'")
    ok(patch(c, dish_id=d, quantity=3))
    c.put("/api/profile", json={"diet": "nonveg", "allergens": ["dairy"], "city": "Mumbai", "address": "1 Test Road"})
    cart = ok(c.get("/api/cart"))
    assert cart["can_order"] is False and cart["items"][0]["allowed"] is False
    assert any("Remove it before ordering" in w for w in cart["warnings"])
    assert code(patch(c, dish_id=d)) == "ALLERGEN_BLOCKED"  # raising is still checked
    assert quantities(ok(patch(c, dish_id=d, quantity=1, mode="set"))) == {d: 1}
    assert ok(patch(c, dish_id=d, quantity=0))["items"] == []


def test_lowering_works_after_the_restaurant_closes(client, conn):
    c = user_with(client)
    d = safe_dish(conn)
    ok(patch(c, dish_id=d, quantity=4))
    conn.execute(text("UPDATE restaurants SET is_open = false WHERE id = :r"), {"r": restaurant_of(conn, d)})
    cart = ok(c.get("/api/cart"))
    assert cart["can_order"] is False and any("closed" in w for w in cart["warnings"])
    assert code(patch(c, dish_id=d)) == "RESTAURANT_CLOSED"
    assert quantities(ok(patch(c, dish_id=d, quantity=2, mode="set"))) == {d: 2}
    assert ok(patch(c, dish_id=d, quantity=0))["items"] == []


# --- empty, version, totals ------------------------------------------------------------------

def test_empty_cart_clears_items_restaurant_extra_allergens_and_max_total_but_keeps_the_cart(client, conn):
    c = user_with(client)
    ok(patch(c, dish_id=safe_dish(conn), quantity=2, exclude_allergens=["mushroom"]))
    conn.execute(text("UPDATE carts SET max_total = 500"))
    cart_id = conn.execute(text("SELECT id FROM carts")).scalar_one()
    before = ok(c.get("/api/cart"))
    assert before["max_total"] == 500
    cart = ok(c.delete("/api/cart"))
    assert cart["items"] == [] and cart["restaurant"] is None
    assert cart["extra_allergens"] == [] and cart["max_total"] is None
    assert cart["version"] == before["version"] + 1
    assert conn.execute(text("SELECT id FROM carts")).scalar_one() == cart_id


def test_every_change_raises_the_version(client, conn):
    c = user_with(client)
    a = safe_dish(conn)
    b = safe_dish(conn, extra="d.restaurant_id <> :r", r=restaurant_of(conn, a))
    versions = [ok(c.get("/api/cart"))["version"]]
    for body in ({"dish_id": a}, {"dish_id": a, "quantity": 3, "mode": "set"}, {"dish_id": a, "exclude_allergens": ["soy"]},
                 {"dish_id": b, "replace_cart": True}, {"dish_id": b, "quantity": 0}):
        versions.append(ok(c.patch("/api/cart", json=body))["version"])
    versions.append(ok(c.delete("/api/cart"))["version"])
    assert versions == sorted(set(versions)) and len(versions) == 7


def test_total_and_eta_use_live_prices_and_the_longest_prep(client, conn):
    c = user_with(client)
    a = safe_dish(conn)
    rid = restaurant_of(conn, a)
    b = safe_dish(conn, extra="d.restaurant_id = :r AND d.id <> :a", r=rid, a=a)
    ok(patch(c, dish_id=a, quantity=2))
    cart = ok(patch(c, dish_id=b, quantity=3))
    price = dict(conn.execute(text("SELECT id, price FROM dishes WHERE id IN (:a, :b)"), {"a": a, "b": b}).all())
    prep = dict(conn.execute(text("SELECT id, prep_minutes FROM dishes WHERE id IN (:a, :b)"), {"a": a, "b": b}).all())
    assert cart["total"] == 2 * price[a] + 3 * price[b]
    assert [i["line_total"] for i in cart["items"]] == [2 * price[a], 3 * price[b]]
    r = conn.execute(text("SELECT lat, lng FROM restaurants WHERE id = :r"), {"r": rid}).one()
    p = conn.execute(text("SELECT lat, lng FROM profiles")).one()
    assert cart["eta_minutes"] == eta.eta_minutes(max(prep.values()), r.lat, r.lng, p.lat, p.lng)
    assert cart["item_count"] == 5 and cart["can_order"] is True and cart["warnings"] == []


def test_budget_only_warns(client, conn):
    c = user_with(client, budget=100)
    d = safe_dish(conn, extra="d.price > 100")
    cart = ok(patch(c, dish_id=d))
    assert cart["can_order"] is True
    assert any("over your ₹100 budget" in w for w in cart["warnings"])


def test_cart_never_returns_descriptions(client, conn):
    c = user_with(client, city="Pune")
    d = dish(conn, "r.id = 'R077'")
    r = patch(c, dish_id=d)
    assert r.status_code == 200, r.text
    body = r.text.lower()
    assert "raw_description" not in body and "ignore" not in body and "instruction" not in body


def test_each_user_sees_only_their_own_cart(client, conn):
    a = user_with(client, email="one@example.com")
    ok(patch(a, dish_id=safe_dish(conn), quantity=2))
    b = user_with(client, email="two@example.com")
    assert ok(b.get("/api/cart"))["items"] == []
    ok(b.delete("/api/cart"))
    assert ok(a.get("/api/cart"))["item_count"] == 2


# --- two requests at once --------------------------------------------------------------------

def test_two_adds_at_the_same_time_cannot_pass_the_limit(seeded):
    """Real separate transactions (not the test savepoint), so the row lock is exercised."""
    from sqlalchemy.orm import Session

    from app.core.errors import AppError
    from app.db.models import Profile, User
    from app.services import cart

    with Session(seeded) as s:
        user = User(email="race@example.com", password_hash="x")
        s.add(user)
        s.flush()
        d = s.execute(text("SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                           "WHERE r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
                           "ORDER BY d.id LIMIT 1")).scalar_one()
        s.add(Profile(user_id=user.id, diet="nonveg", allergens=[], address="1 Test Road", city="Mumbai",
                      lat=19.07, lng=72.87))
        s.commit()
        user_id = user.id

    start, results = threading.Barrier(2), []

    def add():
        with Session(seeded, expire_on_commit=False) as db:
            profile = db.get(Profile, user_id)
            start.wait()
            try:
                cart.change_item(db, profile, cart.CartChange(dish_id=d, quantity=15))
                db.commit()
                results.append("ok")
            except AppError as e:
                db.rollback()
                results.append(e.code)

    try:
        threads = [threading.Thread(target=add) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert sorted(results) == ["QUANTITY_LIMIT", "ok"]
        with Session(seeded) as s:
            q = s.execute(text("SELECT ci.quantity FROM cart_items ci JOIN carts c ON c.id = ci.cart_id "
                               "WHERE c.user_id = :u"), {"u": user_id}).scalar_one()
        assert q == 15
    finally:
        with Session(seeded) as s:
            s.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            s.commit()
