"""The cleanup command: eval users older than 7 days go, with their carts, orders and tokens. Nobody else."""
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.tokens import hash_token
from app.db import cleanup_eval_users
from app.services.cleanup import delete_old_eval_users


def kadai_paneer_over_2000(conn) -> str:
    return conn.execute(text(
        "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.city = 'Pune' AND r.is_open "
        "AND d.name LIKE 'Kadai Paneer%' AND d.price * 10 > 2000 ORDER BY d.id LIMIT 1")).scalar_one()


def order_through_mcp(m, dish, quantity):
    m.ok("add_to_cart", dish_id=dish, quantity=quantity)
    first = m.call("place_order", confirmation_id=m.ok("preview_order")["confirmation_id"])
    if first.get("isError"):  # above Rs 2,000: second confirmation (level-2 id with parent_id)
        assert first["structuredContent"]["error"]["code"] == "RECONFIRMATION_REQUIRED"
        m.ok("place_order", confirmation_id=m.ok("preview_order")["confirmation_id"])


def user_id(conn, m):
    return conn.execute(text("SELECT user_id FROM api_tokens WHERE token_hash = :h"),
                        {"h": hash_token(m.token)}).scalar_one()


def counts(conn, uid) -> dict:
    q = {t: f"SELECT count(*) FROM {t} WHERE user_id = :u" for t in ("orders", "api_tokens", "carts", "profiles",
                                                                     "confirmations")}
    return {t: conn.execute(text(s), {"u": uid}).scalar_one() for t, s in q.items()}


def test_old_eval_users_go_with_everything_they_own(client, conn, eval_mcp):
    dish = kadai_paneer_over_2000(conn)
    old = eval_mcp(diet="veg", city="Pune")
    order_through_mcp(old, dish, 10)  # level-1 and level-2 confirmations
    order_through_mcp(old, dish, 1)
    old_id = user_id(conn, old)
    assert counts(conn, old_id)["orders"] == 2

    recent = eval_mcp(diet="veg", city="Pune")
    order_through_mcp(recent, dish, 1)
    recent_id = user_id(conn, recent)

    real = TestClient(client.app)
    real.post("/api/auth/signup", json={"email": "real@example.com", "password": "password 123"})
    real_id = conn.execute(text("SELECT id FROM users WHERE email = 'real@example.com'")).scalar_one()

    conn.execute(text("UPDATE users SET created_at = now() - interval '8 days' WHERE id IN (:a, :b)"),
                 {"a": old_id, "b": real_id})
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    dry = delete_old_eval_users(db, 7, dry_run=True)
    assert dry == {"users": 1, "orders": 2, "tokens": 1, "deleted": False}
    assert counts(conn, old_id)["orders"] == 2  # dry run deletes nothing

    assert delete_old_eval_users(db, 7)["deleted"] is True
    db.flush()
    assert counts(conn, old_id) == {"orders": 0, "api_tokens": 0, "carts": 0, "profiles": 0, "confirmations": 0}
    assert conn.execute(text("SELECT count(*) FROM users WHERE id = :u"), {"u": old_id}).scalar_one() == 0
    assert counts(conn, recent_id)["orders"] == 1  # younger than 7 days: kept
    assert conn.execute(text("SELECT count(*) FROM users WHERE id = :u"), {"u": real_id}).scalar_one() == 1
    db.close()


def test_nothing_old_means_nothing_deleted(conn, eval_mcp):
    eval_mcp()
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    assert delete_old_eval_users(db, 7) == {"users": 0, "orders": 0, "tokens": 0, "deleted": False}
    db.close()


def test_days_must_be_at_least_1():
    assert cleanup_eval_users.main(["--days", "0"]) == 2
