"""Preview and place orders through the real API on the seeded test database."""
import logging
import threading
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

ROAD = "1 Test Road"


def user_with(client, email="order@example.com", **profile):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": email, "password": "password 123"})
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": ROAD, **profile}
    assert c.put("/api/profile", json=body).status_code == 200
    return c


def safe_dish(conn, city="Mumbai", extra="TRUE", **params) -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = :city AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
        f"AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 AND {extra} "
        "ORDER BY d.id LIMIT 1"), {"city": city, **params}).scalar_one()


def price_of(conn, dish_id) -> int:
    return conn.execute(text("SELECT price FROM dishes WHERE id = :d"), {"d": dish_id}).scalar_one()


def add(c, dish_id, quantity=1, **extra):
    r = c.patch("/api/cart", json={"dish_id": dish_id, "quantity": quantity, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def preview(c, **body):
    return c.post("/api/orders/preview", json=body)


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def code(r):
    return r.json()["error"]["code"]


def place(c, cid):
    return c.post("/api/orders", json={"confirmation_id": cid})


def order_count(conn) -> int:
    return conn.execute(text("SELECT count(*) FROM orders")).scalar_one()


def cart_with(client, conn, quantity=2, **profile):
    c = user_with(client, **profile)
    d = safe_dish(conn)
    add(c, d, quantity)
    return c, d


# --- preview ---------------------------------------------------------------------

def test_preview_needs_login_a_profile_and_a_non_empty_cart(client):
    assert code(client.post("/api/orders/preview", json={})) == "NOT_AUTHENTICATED"
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": "new@example.com", "password": "password 123"})
    assert code(preview(c)) == "PROFILE_NOT_SET"
    assert code(preview(user_with(client))) == "EMPTY_CART"


def test_preview_shows_what_will_be_paid_and_gives_a_10_minute_id(client, conn):
    c, d = cart_with(client, conn, quantity=3)
    p = ok(preview(c))
    assert p["confirmation_id"].startswith("cf_") and len(p["confirmation_id"]) > 20
    assert p["level"] == 1 and p["needs_reconfirmation"] is False and p["valid_minutes"] == 10
    assert p["total"] == 3 * price_of(conn, d)
    assert p["items"] == [{"dish_id": d, "name": p["items"][0]["name"], "price": price_of(conn, d),
                           "quantity": 3, "line_total": 3 * price_of(conn, d)}]
    assert p["address"] == ROAD and p["city"] == "Mumbai" and p["eta_minutes"] > 0
    # Expiry is set by the database clock: exactly 10 minutes after the database's created_at.
    gap = conn.execute(text("SELECT expires_at - created_at FROM confirmations")).scalar_one()
    assert gap == timedelta(minutes=10)


def test_preview_rechecks_safety(client, conn):
    c = user_with(client)
    d = conn.execute(text("SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                          "WHERE r.city = 'Mumbai' AND r.is_open AND 'dairy' = ANY(d.allergens) ORDER BY d.id LIMIT 1")
                     ).scalar_one()
    add(c, d)
    c.put("/api/profile", json={"diet": "nonveg", "allergens": ["dairy"], "city": "Mumbai", "address": ROAD})
    assert code(preview(c)) == "ALLERGEN_BLOCKED"
    assert conn.execute(text("SELECT count(*) FROM confirmations")).scalar_one() == 0


def test_requests_never_send_prices_or_totals(client, conn):
    c, _ = cart_with(client, conn)
    assert code(preview(c, total=1)) == "INVALID_INPUT"
    cid = ok(preview(c))["confirmation_id"]
    assert code(c.post("/api/orders", json={"confirmation_id": cid, "total": 1})) == "INVALID_INPUT"
    assert code(c.post("/api/orders", json={"confirmation_id": cid, "items": []})) == "INVALID_INPUT"


# --- max_total and budget ----------------------------------------------------------

def test_max_total_blocks_previews_above_it_and_is_saved_even_when_it_refuses(client, conn):
    c, d = cart_with(client, conn)
    total = 2 * price_of(conn, d)
    r = preview(c, max_total=total - 1)
    assert code(r) == "MAX_TOTAL_EXCEEDED" and f"₹{total}" in r.json()["error"]["message"]
    assert ok(c.get("/api/cart"))["max_total"] == total - 1
    assert code(preview(c)) == "MAX_TOTAL_EXCEEDED"  # no max_total sent: the saved one stays


def test_a_total_equal_to_max_total_is_allowed_and_a_new_limit_replaces_the_old(client, conn):
    c, d = cart_with(client, conn)
    total = 2 * price_of(conn, d)
    assert code(preview(c, max_total=total - 1)) == "MAX_TOTAL_EXCEEDED"
    p = ok(preview(c, max_total=total))
    assert p["max_total"] == total and ok(c.get("/api/cart"))["max_total"] == total
    assert ok(preview(c, max_total=total + 500))["max_total"] == total + 500
    assert ok(preview(c))["max_total"] == total + 500


def test_bad_max_total_is_refused(client, conn):
    c, _ = cart_with(client, conn)
    for value in (0, -5, 1_000_001):
        assert code(preview(c, max_total=value)) == "INVALID_MAX_TOTAL", value
    assert code(preview(c, max_total="300")) == "INVALID_INPUT"
    assert code(preview(c, max_total=2.5)) == "INVALID_INPUT"


def test_profile_budget_only_warns(client, conn):
    c, d = cart_with(client, conn, budget=50)
    p = ok(preview(c))
    assert any("over your ₹50 budget" in w for w in p["warnings"])
    assert ok(place(c, p["confirmation_id"]))["total"] == p["total"]


# --- placing ------------------------------------------------------------------------

def test_place_creates_the_order_and_clears_the_cart(client, conn):
    c, d = cart_with(client, conn, quantity=2)
    add(c, d, 1, exclude_allergens=["mushroom"])
    p = ok(preview(c, max_total=100000))
    order = ok(place(c, p["confirmation_id"]))
    assert order["total"] == p["total"] == 3 * price_of(conn, d)
    assert [(i["dish_id"], i["quantity"], i["price"]) for i in order["items"]] == [(d, 3, price_of(conn, d))]
    assert order["address"] == ROAD and order["city"] == "Mumbai" and order["eta_minutes"] == p["eta_minutes"]
    cart = ok(c.get("/api/cart"))
    assert cart["items"] == [] and cart["extra_allergens"] == [] and cart["max_total"] is None
    assert ok(c.get(f"/api/orders/{order['id']}")) == order
    assert [o["id"] for o in ok(c.get("/api/orders"))] == [order["id"]]


def test_order_keeps_the_address_coordinates_and_prices_fixed_at_preview(client, conn):
    c, d = cart_with(client, conn)
    p = ok(preview(c))
    profile = conn.execute(text("SELECT address, city, lat, lng FROM profiles")).one()
    order = ok(place(c, p["confirmation_id"]))
    row = conn.execute(text("SELECT address, city, lat, lng FROM orders WHERE id = :o"), {"o": order["id"]}).one()
    assert tuple(row) == tuple(profile)
    conn.execute(text("UPDATE dishes SET price = price + 50 WHERE id = :d"), {"d": d})
    assert ok(c.get(f"/api/orders/{order['id']}"))["items"][0]["price"] == p["items"][0]["price"]


def test_the_order_page_gets_both_ends_of_the_delivery_and_only_for_its_owner(client, conn):
    c, d = cart_with(client, conn)
    order = ok(place(c, ok(preview(c))["confirmation_id"]))
    shop = conn.execute(text("SELECT r.lat, r.lng FROM restaurants r JOIN dishes d ON d.restaurant_id = r.id "
                             "WHERE d.id = :d"), {"d": d}).one()
    home = conn.execute(text("SELECT lat, lng FROM orders WHERE id = :o"), {"o": order["id"]}).one()
    m = ok(c.get(f"/api/orders/{order['id']}"))["map"]
    assert m["restaurant"] == {"lat": float(shop.lat), "lng": float(shop.lng)}
    assert m["delivery"] == {"lat": float(home.lat), "lng": float(home.lng)}
    assert isinstance(m["distance_km"], float) and 0 <= m["distance_km"] < 100
    assert order["map"] == m and ok(c.get("/api/orders"))[0]["map"] == m
    other = user_with(client, email="map-other@example.com")
    r = other.get(f"/api/orders/{order['id']}")
    assert r.status_code == 404 and code(r) == "ORDER_NOT_FOUND" and "lat" not in r.text


def test_fake_id_is_not_found(client, conn):
    c, _ = cart_with(client, conn)
    for fake in ("cf_does-not-exist", "x", "cf_" + "a" * 200):
        r = place(c, fake)
        assert r.status_code == 404 and code(r) == "CONFIRMATION_NOT_FOUND"


def test_another_users_real_id_looks_exactly_like_a_fake_one(client, conn):
    owner, _ = cart_with(client, conn, email="owner@example.com")
    cid = ok(preview(owner))["confirmation_id"]
    thief, _ = cart_with(client, conn, email="thief@example.com")
    theirs = place(thief, cid)
    fake = place(thief, "cf_does-not-exist")
    assert theirs.status_code == fake.status_code == 404
    assert theirs.json() == fake.json()
    assert order_count(conn) == 0
    assert ok(place(owner, cid))["total"] > 0  # the owner's id still works


def test_expired_id_is_refused(client, conn):
    c, _ = cart_with(client, conn)
    cid = ok(preview(c))["confirmation_id"]
    conn.execute(text("UPDATE confirmations SET created_at = now() - interval '11 minutes', "
                      "expires_at = now() - interval '1 minute'"))
    r = place(c, cid)
    assert r.status_code == 410 and code(r) == "CONFIRMATION_EXPIRED"
    assert order_count(conn) == 0


def test_reused_id_is_refused(client, conn):
    c, d = cart_with(client, conn)
    cid = ok(preview(c))["confirmation_id"]
    ok(place(c, cid))
    add(c, d)
    r = place(c, cid)
    assert r.status_code == 409 and code(r) == "CONFIRMATION_USED"
    assert order_count(conn) == 1


def test_any_change_after_preview_makes_the_id_stale(client, conn):
    c, d = cart_with(client, conn)
    changes = [
        lambda: add(c, d, 1),
        lambda: add(c, d, 0, mode="set") and add(c, d, 2),
        lambda: add(c, d, 1, mode="add", exclude_allergens=["mushroom"]) and add(c, d, 2, mode="set"),
        lambda: c.put("/api/profile", json={"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "2 New Road"}),
        lambda: conn.execute(text("UPDATE dishes SET price = price + 1 WHERE id = :d"), {"d": d}),
        lambda: ok(preview(c, max_total=99999)),
    ]
    for change in changes:
        cid = ok(preview(c))["confirmation_id"]
        change()
        r = place(c, cid)
        assert code(r) == "CONFIRMATION_STALE", change
    assert order_count(conn) == 0


def test_a_dish_that_becomes_unsafe_after_preview_is_refused_at_place(client, conn):
    c = user_with(client)
    d = conn.execute(text("SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                          "WHERE r.city = 'Mumbai' AND r.is_open AND 'dairy' = ANY(d.allergens) ORDER BY d.id LIMIT 1")
                     ).scalar_one()
    add(c, d)
    cid = ok(preview(c))["confirmation_id"]
    c.put("/api/profile", json={"diet": "nonveg", "allergens": ["dairy"], "city": "Mumbai", "address": ROAD})
    assert code(place(c, cid)) == "ALLERGEN_BLOCKED"
    assert order_count(conn) == 0


def test_a_restaurant_that_closes_after_preview_is_refused_at_place(client, conn):
    c, d = cart_with(client, conn)
    cid = ok(preview(c))["confirmation_id"]
    conn.execute(text("UPDATE restaurants SET is_open = false WHERE id = (SELECT restaurant_id FROM dishes WHERE id = :d)"),
                 {"d": d})
    assert code(place(c, cid)) == "RESTAURANT_CLOSED"
    assert order_count(conn) == 0


# --- the Rs 2,000 rule ------------------------------------------------------------------------

def cart_totalling(client, conn, total_parts, **profile):
    """A cart whose dishes are re-priced (inside the test transaction) to reach an exact total."""
    c = user_with(client, **profile)
    first = safe_dish(conn)
    rid = conn.execute(text("SELECT restaurant_id FROM dishes WHERE id = :d"), {"d": first}).scalar_one()
    dishes = conn.execute(text("SELECT id FROM dishes WHERE restaurant_id = :r ORDER BY id"), {"r": rid}).scalars().all()
    for dish_id, (price, qty) in zip(dishes, total_parts):
        conn.execute(text("UPDATE dishes SET price = :p, veg_type = 'veg', allergens = '{}', inferred_allergens = '{}', "
                          "allergens_known = true WHERE id = :d"), {"p": price, "d": dish_id})
        add(c, dish_id, qty)
    return c


def test_exactly_2000_needs_one_confirmation(client, conn):
    c = cart_totalling(client, conn, [(100, 20)])
    p = ok(preview(c))
    assert p["total"] == 2000 and p["needs_reconfirmation"] is False
    assert ok(place(c, p["confirmation_id"]))["total"] == 2000


def test_above_2000_needs_a_second_confirmation_with_a_level_2_id(client, conn):
    c = cart_totalling(client, conn, [(100, 20), (1, 1)])
    first = ok(preview(c))
    assert first["total"] == 2001 and first["needs_reconfirmation"] is True and first["level"] == 1
    r = place(c, first["confirmation_id"])
    assert r.status_code == 409 and code(r) == "RECONFIRMATION_REQUIRED"
    assert r.json()["error"]["message"] == "This order is ₹2001, above ₹2,000."
    assert r.json()["error"]["next_step"] == "Show the user the total, ask again, then call preview again for a new id."
    assert order_count(conn) == 0
    assert code(place(c, first["confirmation_id"])) == "CONFIRMATION_USED"  # the level-1 id is spent

    second = ok(preview(c))
    assert second["level"] == 2 and second["needs_reconfirmation"] is False
    parent = conn.execute(text("SELECT parent_id FROM confirmations WHERE id = :i"),
                          {"i": second["confirmation_id"]}).scalar_one()
    assert parent == first["confirmation_id"]
    order = ok(place(c, second["confirmation_id"]))
    assert order["total"] == 2001 and order_count(conn) == 1
    assert code(place(c, second["confirmation_id"])) == "CONFIRMATION_USED"  # level-2 is single use too


def test_level_2_ids_expire_after_10_minutes(client, conn):
    c = cart_totalling(client, conn, [(150, 20)])
    assert code(place(c, ok(preview(c))["confirmation_id"])) == "RECONFIRMATION_REQUIRED"
    second = ok(preview(c))
    assert second["level"] == 2
    gap = conn.execute(text("SELECT expires_at - created_at FROM confirmations WHERE id = :i"),
                       {"i": second["confirmation_id"]}).scalar_one()
    assert gap == timedelta(minutes=10)
    conn.execute(text("UPDATE confirmations SET created_at = now() - interval '11 minutes', "
                      "expires_at = now() - interval '1 minute' WHERE id = :i"), {"i": second["confirmation_id"]})
    assert code(place(c, second["confirmation_id"])) == "CONFIRMATION_EXPIRED"


def test_a_changed_cart_after_reconfirmation_starts_again_at_level_1(client, conn):
    c = cart_totalling(client, conn, [(150, 20)])
    assert code(place(c, ok(preview(c))["confirmation_id"])) == "RECONFIRMATION_REQUIRED"
    d = conn.execute(text("SELECT dish_id FROM cart_items")).scalar_one()
    add(c, d, 19, mode="set")
    p = ok(preview(c))
    assert p["total"] == 2850 and p["level"] == 1 and p["needs_reconfirmation"] is True


def test_a_real_order_above_2000_kadai_paneer_in_pune(client, conn):
    """No re-pricing: real dataset prices prove the reconfirmation rule end to end."""
    c = user_with(client, diet="veg", city="Pune")
    dish_id, price = conn.execute(text(
        "SELECT d.id, d.price FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = 'Pune' AND r.is_open AND d.name LIKE 'Kadai Paneer%' AND d.price * 10 > 2000 "
        "ORDER BY d.id LIMIT 1")).one()
    add(c, dish_id, 10)
    first = ok(preview(c))
    assert first["total"] == 10 * price > 2000 and first["needs_reconfirmation"]
    assert code(place(c, first["confirmation_id"])) == "RECONFIRMATION_REQUIRED"
    second = ok(preview(c))
    assert second["level"] == 2
    order = ok(place(c, second["confirmation_id"]))
    assert order["total"] == 10 * price and order["items"][0]["quantity"] == 10


# --- privacy -----------------------------------------------------------------------------------

def test_confirmation_ids_never_appear_in_errors_or_logs(client, conn, caplog):
    caplog.set_level(logging.DEBUG)
    owner, d = cart_with(client, conn, email="owner@example.com")
    cid = ok(preview(owner))["confirmation_id"]
    other, _ = cart_with(client, conn, email="other@example.com")
    bodies = [place(other, cid).text]
    add(owner, d)
    bodies.append(place(owner, cid).text)  # stale
    conn.execute(text("UPDATE confirmations SET created_at = now() - interval '11 minutes', "
                      "expires_at = now() - interval '1 minute' WHERE id = :i"), {"i": cid})
    bodies.append(place(owner, cid).text)  # expired
    bodies.append(owner.post("/api/orders", json={"confirmation_id": cid, "total": 5}).text)  # invalid input
    for body in bodies:
        assert '"error"' in body and cid not in body
    assert cid not in caplog.text


def test_orders_are_private(client, conn):
    a, _ = cart_with(client, conn, email="a@example.com")
    order = ok(place(a, ok(preview(a))["confirmation_id"]))
    b = user_with(client, email="b@example.com")
    assert code(b.get(f"/api/orders/{order['id']}")) == "ORDER_NOT_FOUND"
    assert ok(b.get("/api/orders")) == []
    assert code(b.get("/api/orders/not-a-uuid")) == "ORDER_NOT_FOUND"


# --- two clicks at once ---------------------------------------------------------------------------

def test_two_places_at_once_create_one_order(seeded):
    """Real separate transactions, so the row lock and the unique confirmation_id are exercised."""
    from sqlalchemy.orm import Session

    from app.core.errors import AppError
    from app.db.models import Profile, User
    from app.services import cart, orders

    with Session(seeded, expire_on_commit=False) as s:
        user = User(email="double@example.com", password_hash="x")
        s.add(user)
        s.flush()
        dish_id = s.execute(text("SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                                 "WHERE r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
                                 "AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 "
                                 "ORDER BY d.id LIMIT 1")).scalar_one()
        profile = Profile(user_id=user.id, diet="nonveg", allergens=[], address=ROAD, city="Mumbai", lat=19.07, lng=72.87)
        s.add(profile)
        s.flush()
        cart.change_item(s, profile, cart.CartChange(dish_id=dish_id, quantity=2))
        cid = orders.preview(s, profile)["confirmation_id"]
        s.commit()
        user_id = user.id

    start, results = threading.Barrier(2), []

    def go():
        with Session(seeded, expire_on_commit=False) as db:
            p = db.get(Profile, user_id)
            start.wait()
            try:
                orders.place(db, p, cid)
                db.commit()
                results.append("ok")
            except AppError as e:
                db.rollback()
                results.append(e.code)

    try:
        threads = [threading.Thread(target=go) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert sorted(results) == ["CONFIRMATION_USED", "ok"]
        with Session(seeded) as s:
            assert s.execute(text("SELECT count(*) FROM orders WHERE user_id = :u"), {"u": user_id}).scalar_one() == 1
    finally:
        with Session(seeded) as s:
            s.execute(text("DELETE FROM orders WHERE user_id = :u"), {"u": user_id})
            s.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            s.commit()
