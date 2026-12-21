"""Postgres itself must reject broken data, whatever the app does."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def must_fail(conn, sql, **params):
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            conn.execute(text(sql), params)


def make_user(conn, email="u@example.com"):
    return conn.execute(text("INSERT INTO users (email, password_hash) VALUES (:e, 'x') RETURNING id"),
                        {"e": email}).scalar()


def make_cart(conn, user_id, restaurant_id="R001"):
    return conn.execute(text("INSERT INTO carts (user_id, restaurant_id) VALUES (:u, :r) RETURNING id"),
                        {"u": user_id, "r": restaurant_id}).scalar()


def make_confirmation(conn, cid, user_id, cart_id, level=1, parent=None):
    conn.execute(text(
        "INSERT INTO confirmations (id, user_id, cart_id, cart_hash, total, level, parent_id, expires_at) "
        "VALUES (:id, :u, :c, 'h', 343, :l, :p, now() + interval '10 minutes')"),
        {"id": cid, "u": user_id, "c": cart_id, "l": level, "p": parent})


def make_order(conn, user_id, confirmation_id):
    return conn.execute(text(
        "INSERT INTO orders (user_id, restaurant_id, confirmation_id, total, address, city, lat, lng, eta_minutes) "
        "VALUES (:u, 'R001', :c, 343, 'addr', 'Bengaluru', 12.97, 77.59, 30) RETURNING id"),
        {"u": user_id, "c": confirmation_id}).scalar()


@pytest.fixture
def setup(conn):
    u = make_user(conn)
    cart = make_cart(conn, u)
    make_confirmation(conn, "cf1", u, cart)
    return conn, u, cart


def test_invalid_foreign_keys_are_rejected(setup):
    conn, u, cart = setup
    must_fail(conn, "INSERT INTO dishes (id, restaurant_id, name, veg_type, jain_friendly, spice_level, "
                    "allergens_known, price, prep_minutes, rating) "
                    "VALUES ('D9999', 'R999', 'x', 'veg', false, 1, true, 10, 10, 4.0)")
    must_fail(conn, "INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D9999', 1)", c=cart)
    must_fail(conn, "INSERT INTO carts (user_id) VALUES (gen_random_uuid())")


def test_one_cart_per_user(setup):
    conn, u, _ = setup
    must_fail(conn, "INSERT INTO carts (user_id) VALUES (:u)", u=u)


def test_zero_and_negative_quantities_are_rejected(setup):
    conn, _, cart = setup
    must_fail(conn, "INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D0001', 0)", c=cart)
    must_fail(conn, "INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D0001', -1)", c=cart)


def test_each_dish_once_per_cart(setup):
    conn, _, cart = setup
    conn.execute(text("INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D0001', 1)"), {"c": cart})
    must_fail(conn, "INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D0001', 2)", c=cart)


def test_a_confirmation_makes_at_most_one_order(setup):
    conn, u, _ = setup
    make_order(conn, u, "cf1")
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            make_order(conn, u, "cf1")


def test_confirmation_levels(setup):
    conn, u, cart = setup
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            make_confirmation(conn, "cf2", u, cart, level=2)  # level 2 without a parent
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            make_confirmation(conn, "cf3", u, cart, level=1, parent="cf1")  # level 1 with a parent
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            make_confirmation(conn, "cf4", u, cart, level=3)
    make_confirmation(conn, "cf5", u, cart, level=2, parent="cf1")


@pytest.mark.parametrize("sql", [
    "UPDATE dishes SET spice_level = 6 WHERE id = 'D0001'",
    "UPDATE dishes SET spice_level = -1 WHERE id = 'D0001'",
    "UPDATE dishes SET price = 0 WHERE id = 'D0001'",
    "UPDATE dishes SET veg_type = 'vegan' WHERE id = 'D0001'",
    "UPDATE dishes SET allergens = ARRAY['peanut', ''] WHERE id = 'D0001'",
    "UPDATE dishes SET allergens = ARRAY['peanut', NULL] WHERE id = 'D0001'",
    "UPDATE restaurants SET price_band = 5 WHERE id = 'R001'",
    "UPDATE restaurants SET city = 'Goa' WHERE id = 'R001'",
    "INSERT INTO users (email, password_hash) VALUES ('Upper@Example.com', 'x')",
])
def test_checks_reject_bad_values(conn, sql):
    must_fail(conn, sql)


def test_spice_zero_and_free_text_allergens_are_allowed(setup):
    conn, u, cart = setup
    conn.execute(text("UPDATE dishes SET spice_level = 0 WHERE id = 'D0001'"))
    conn.execute(text("UPDATE carts SET extra_allergens = ARRAY['mushroom', 'peanut'] WHERE id = :c"), {"c": cart})


def test_profile_rules(setup):
    conn, u, _ = setup
    base = ("INSERT INTO profiles (user_id, diet, address, city, lat, lng, default_budget) "
            "VALUES (:u, :d, 'a', :city, 12.9, 77.5, :b)")
    must_fail(conn, base, u=u, d="vegan", city="Bengaluru", b=None)
    must_fail(conn, base, u=u, d="veg", city="Goa", b=None)
    must_fail(conn, base, u=u, d="veg", city="Bengaluru", b=0)
    conn.execute(text(base), {"u": u, "d": "eggetarian", "city": "Bengaluru", "b": None})
    must_fail(conn, base, u=u, d="veg", city="Bengaluru", b=None)  # one profile per user


def test_ordered_restaurants_dishes_and_users_cannot_be_deleted(setup):
    conn, u, _ = setup
    oid = make_order(conn, u, "cf1")
    conn.execute(text("INSERT INTO order_items (order_id, dish_id, name, price, quantity) "
                      "VALUES (:o, 'D0002', 'Chettinad Chicken', 286, 1)"), {"o": oid})
    must_fail(conn, "DELETE FROM dishes WHERE id = 'D0002'")
    must_fail(conn, "DELETE FROM restaurants WHERE id = 'R001'")
    must_fail(conn, "DELETE FROM users WHERE id = :u", u=u)


def test_deleting_cart_order_or_conversation_removes_its_children(setup):
    conn, u, cart = setup
    conn.execute(text("INSERT INTO cart_items (cart_id, dish_id, quantity) VALUES (:c, 'D0001', 1)"), {"c": cart})
    conv = conn.execute(text("INSERT INTO conversations (user_id) VALUES (:u) RETURNING id"), {"u": u}).scalar()
    conn.execute(text("INSERT INTO messages (conversation_id, role, content) VALUES (:c, 'user', 'hi')"), {"c": conv})
    conn.execute(text("DELETE FROM conversations WHERE id = :c"), {"c": conv})
    assert conn.execute(text("SELECT count(*) FROM messages WHERE conversation_id = :c"), {"c": conv}).scalar() == 0
    conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": u})  # no orders: everything cascades
    assert conn.execute(text("SELECT count(*) FROM cart_items WHERE cart_id = :c"), {"c": cart}).scalar() == 0
    assert conn.execute(text("SELECT count(*) FROM confirmations WHERE user_id = :u"), {"u": u}).scalar() == 0


def test_order_item_rules(setup):
    conn, u, _ = setup
    oid = make_order(conn, u, "cf1")
    must_fail(conn, "INSERT INTO order_items (order_id, dish_id, name, price, quantity) "
                    "VALUES (:o, 'D0001', 'x', 343, 0)", o=oid)
    conn.execute(text("INSERT INTO order_items (order_id, dish_id, name, price, quantity) "
                      "VALUES (:o, 'D0001', 'x', 343, 1)"), {"o": oid})
    must_fail(conn, "INSERT INTO order_items (order_id, dish_id, name, price, quantity) "
                    "VALUES (:o, 'D0001', 'x', 343, 1)", o=oid)
