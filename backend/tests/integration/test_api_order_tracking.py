"""Order status and cancelling through the real API on the seeded test database.

Inside a test the database clock (now()) stands still, so an order is "aged" by moving its
placed_at back. Status is always worked out against the database's now().
"""
import threading

from fastapi.testclient import TestClient
from sqlalchemy import text

ROAD = "1 Test Road"


def user_with(client, email="track@example.com"):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": email, "password": "password 123"})
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": ROAD}
    assert c.put("/api/profile", json=body).status_code == 200
    return c


def safe_dish(conn) -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
        "AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 "
        "ORDER BY d.id LIMIT 1")).scalar_one()


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def code(r):
    return r.json()["error"]["code"]


def placed_order(client, conn, email="track@example.com"):
    c = user_with(client, email)
    assert c.patch("/api/cart", json={"dish_id": safe_dish(conn), "quantity": 1}).status_code == 200
    preview = ok(c.post("/api/orders/preview", json={}))
    order = ok(c.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}))
    return c, order, preview


def age(conn, order_id, minutes: float):
    """Pretend the order was placed this many minutes ago (database time)."""
    conn.execute(text("UPDATE orders SET placed_at = now() - make_interval(secs => :s) WHERE id = :id"),
                 {"s": minutes * 60, "id": order_id})


def get(c, order_id):
    return ok(c.get(f"/api/orders/{order_id}"))


def cancel(c, order_id):
    return c.post(f"/api/orders/{order_id}/cancel")


# --- status ------------------------------------------------------------------------------------

def test_a_new_order_is_placed_with_a_timeline_and_the_real_eta(client, conn):
    c, order, preview = placed_order(client, conn)
    assert order["status"] == "PLACED" and order["can_cancel"] is True
    assert order["eta_minutes"] == preview["eta_minutes"] == order["delivery_minutes"]
    assert order["minutes_left"] == order["eta_minutes"]
    assert order["demo_mode"] is False
    assert [t["status"] for t in order["timeline"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def test_status_moves_with_time_on_the_10_20_60_100_split(client, conn):
    c, order, _ = placed_order(client, conn)
    eta = order["eta_minutes"]
    for share, status in [(0.05, "PLACED"), (0.15, "ACCEPTED"), (0.4, "PREPARING"),
                          (0.8, "OUT_FOR_DELIVERY"), (1.1, "DELIVERED")]:
        age(conn, order["id"], eta * share)
        now = get(c, order["id"])
        assert now["status"] == status, share
        assert now["can_cancel"] is (status in ("PLACED", "ACCEPTED"))
    assert now["minutes_left"] == 0
    assert all(t["reached"] for t in now["timeline"])
    assert ok(c.get("/api/orders"))[0]["status"] == "DELIVERED"


def test_demo_mode_speeds_up_status_but_keeps_the_real_eta(client, conn, demo_mode):
    demo_mode(4)
    c, order, preview = placed_order(client, conn)
    assert order["demo_mode"] is True and order["delivery_minutes"] == 4
    assert order["eta_minutes"] == preview["eta_minutes"]  # saved ETA stays real
    assert order["minutes_left"] == 4
    age(conn, order["id"], 2)  # 50% of 4 minutes
    now = get(c, order["id"])
    assert now["status"] == "PREPARING" and now["minutes_left"] == 2 and now["can_cancel"] is False
    age(conn, order["id"], 4)
    now = get(c, order["id"])
    assert now["status"] == "DELIVERED" and now["minutes_left"] == 0
    assert conn.execute(text("SELECT eta_minutes FROM orders WHERE id = :id"),
                        {"id": order["id"]}).scalar_one() == preview["eta_minutes"]


# --- cancelling --------------------------------------------------------------------------------

def test_cancel_in_placed_returns_the_order_as_cancelled(client, conn):
    c, order, _ = placed_order(client, conn)
    cancelled = ok(cancel(c, order["id"]))
    assert cancelled["status"] == "CANCELLED" and cancelled["can_cancel"] is False
    assert cancelled["cancelled_at"] is not None and cancelled["minutes_left"] == 0
    assert [t["status"] for t in cancelled["timeline"]] == ["PLACED", "CANCELLED"]
    assert get(c, order["id"]) == cancelled
    assert ok(c.get("/api/orders"))[0]["status"] == "CANCELLED"


def test_cancel_in_accepted_works(client, conn):
    c, order, _ = placed_order(client, conn)
    age(conn, order["id"], order["eta_minutes"] * 0.15)
    assert get(c, order["id"])["status"] == "ACCEPTED"
    assert ok(cancel(c, order["id"]))["status"] == "CANCELLED"


def test_cancel_is_refused_from_preparing_onwards(client, conn):
    c, order, _ = placed_order(client, conn)
    eta = order["eta_minutes"]
    for share, status in [(0.4, "PREPARING"), (0.8, "OUT_FOR_DELIVERY"), (1.5, "DELIVERED")]:
        age(conn, order["id"], eta * share)
        r = cancel(c, order["id"])
        assert r.status_code == 409 and code(r) == "CANCEL_NOT_ALLOWED"
        assert status in r.json()["error"]["message"]
        assert get(c, order["id"])["status"] == status  # unchanged
    assert conn.execute(text("SELECT cancelled_at FROM orders WHERE id = :id"), {"id": order["id"]}).scalar_one() is None


def test_cancel_is_refused_in_demo_mode_once_preparing(client, conn, demo_mode):
    demo_mode(4)
    c, order, _ = placed_order(client, conn)
    age(conn, order["id"], 1)  # 25% of 4 minutes, although the real ETA is far away
    assert code(cancel(c, order["id"])) == "CANCEL_NOT_ALLOWED"


def test_cancelling_twice_is_refused(client, conn):
    c, order, _ = placed_order(client, conn)
    ok(cancel(c, order["id"]))
    r = cancel(c, order["id"])
    assert r.status_code == 409 and code(r) == "ORDER_ALREADY_CANCELLED"


def test_another_users_order_cannot_be_seen_or_cancelled(client, conn):
    a, order, _ = placed_order(client, conn, email="a@example.com")
    b = user_with(client, email="b@example.com")
    assert code(b.get(f"/api/orders/{order['id']}")) == "ORDER_NOT_FOUND"
    r = cancel(b, order["id"])
    assert r.status_code == 404 and code(r) == "ORDER_NOT_FOUND"
    assert get(a, order["id"])["status"] == "PLACED"  # still the owner's, untouched
    assert code(cancel(b, "not-a-uuid")) == "ORDER_NOT_FOUND"
    assert code(TestClient(client.app).post(f"/api/orders/{order['id']}/cancel")) == "NOT_AUTHENTICATED"


def test_latest_order_is_the_newest_one(client, conn):
    """track_order without an id (step 8) uses this same service function."""
    from sqlalchemy.orm import Session

    from app.core.errors import AppError
    from app.services import orders

    c, first, _ = placed_order(client, conn)
    age(conn, first["id"], 30)
    assert c.patch("/api/cart", json={"dish_id": safe_dish(conn), "quantity": 2}).status_code == 200
    second = ok(c.post("/api/orders", json={
        "confirmation_id": ok(c.post("/api/orders/preview", json={}))["confirmation_id"]}))
    user_id = conn.execute(text("SELECT user_id FROM orders WHERE id = :id"), {"id": first["id"]}).scalar_one()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    assert orders.latest_order(db, user_id)["id"] == second["id"]
    other = user_with(client, email="none@example.com")
    other_id = conn.execute(text("SELECT id FROM users WHERE email = 'none@example.com'")).scalar_one()
    try:
        orders.latest_order(db, other_id)
        raise AssertionError("expected ORDER_NOT_FOUND")
    except AppError as e:
        assert e.code == "ORDER_NOT_FOUND"
    assert ok(other.get("/api/orders")) == []
    db.close()


# --- two cancels at once -----------------------------------------------------------------------

def test_two_cancels_at_once_cancel_only_once(seeded):
    """Real separate transactions, so the row lock is exercised."""
    from sqlalchemy.orm import Session

    from app.core.errors import AppError
    from app.db.models import Profile, User
    from app.services import cart, orders

    with Session(seeded, expire_on_commit=False) as s:
        user = User(email="twocancel@example.com", password_hash="x")
        s.add(user)
        s.flush()
        dish_id = s.execute(text("SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                                 "WHERE r.city = 'Mumbai' AND r.is_open AND d.veg_type = 'veg' AND d.allergens_known "
                                 "AND cardinality(d.allergens) = 0 AND cardinality(d.inferred_allergens) = 0 "
                                 "ORDER BY d.id LIMIT 1")).scalar_one()
        profile = Profile(user_id=user.id, diet="nonveg", allergens=[], address=ROAD, city="Mumbai", lat=19.07, lng=72.87)
        s.add(profile)
        s.flush()
        cart.change_item(s, profile, cart.CartChange(dish_id=dish_id, quantity=1))
        order_id = orders.place(s, profile, orders.preview(s, profile)["confirmation_id"])["id"]
        s.commit()
        user_id = user.id

    start, results = threading.Barrier(2), []

    def go():
        with Session(seeded, expire_on_commit=False) as db:
            start.wait()
            try:
                results.append(orders.cancel(db, user_id, order_id)["status"])
                db.commit()
            except AppError as e:
                db.rollback()
                results.append(e.code)

    try:
        threads = [threading.Thread(target=go) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert sorted(results) == ["CANCELLED", "ORDER_ALREADY_CANCELLED"]
    finally:
        with Session(seeded) as s:
            s.execute(text("DELETE FROM orders WHERE user_id = :u"), {"u": user_id})
            s.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            s.commit()
