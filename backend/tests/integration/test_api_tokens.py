"""MCP access tokens: create, list and revoke with the login cookie; bearer tokens can't manage anything."""
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import McpClient


def logged_in(client, email="tokens@example.com"):
    c = TestClient(client.app)
    c.post("/api/auth/signup", json={"email": email, "password": "password 123"})
    c.put("/api/profile", json={"diet": "nonveg", "allergens": [], "city": "Mumbai", "address": "1 Road"})
    return c


def test_tokens_need_the_login_cookie(client):
    for r in (client.get("/api/tokens"), client.post("/api/tokens", json={}), client.delete("/api/tokens/x")):
        assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_create_shows_the_raw_token_once_and_stores_only_its_hash(client, conn):
    c = logged_in(client)
    r = c.post("/api/tokens", json={"label": "Claude Desktop"})
    assert r.status_code == 201
    made = r.json()
    assert made["token"].startswith("twt_") and len(made["token"]) > 40
    assert made["label"] == "Claude Desktop" and made["expires_at"]
    listed = c.get("/api/tokens").json()
    assert listed == [{k: made[k] for k in ("id", "label", "created_at", "expires_at")}]
    assert made["token"] not in str(listed)
    stored = conn.execute(text("SELECT token_hash FROM api_tokens WHERE id = :i"), {"i": made["id"]}).scalar_one()
    assert stored != made["token"] and made["token"] not in stored and len(stored) == 64


def test_default_label_and_label_rules(client):
    c = logged_in(client)
    assert c.post("/api/tokens").json()["label"] == "AI assistant"
    assert c.post("/api/tokens", json={"label": "  My\u200b laptop\n "}).json()["label"] == "My laptop"
    r = c.post("/api/tokens", json={"label": "x" * 61})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_LABEL"
    assert c.post("/api/tokens", json={"label": 5}).json()["error"]["code"] == "INVALID_INPUT"


def test_tokens_expire_after_30_days(client, conn):
    c = logged_in(client)
    made = c.post("/api/tokens", json={}).json()
    days = conn.execute(text("SELECT extract(day FROM expires_at - created_at) FROM api_tokens WHERE id = :i"),
                        {"i": made["id"]}).scalar_one()
    assert int(days) in (29, 30)


def test_at_most_10_active_tokens(client):
    c = logged_in(client)
    ids = [c.post("/api/tokens", json={}).json()["id"] for _ in range(10)]
    r = c.post("/api/tokens", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "TOKEN_LIMIT"
    c.delete(f"/api/tokens/{ids[0]}")
    assert c.post("/api/tokens", json={}).status_code == 201


def test_revoke_stops_the_token_at_once(client):
    c = logged_in(client)
    made = c.post("/api/tokens", json={}).json()
    m = McpClient(client, made["token"])
    assert m.post("tools/list").status_code == 200
    r = c.delete(f"/api/tokens/{made['id']}")
    assert r.status_code == 200 and r.json() == {"id": made["id"], "revoked": True}
    assert m.post("tools/list").status_code == 401
    assert c.get("/api/tokens").json() == []
    assert c.delete(f"/api/tokens/{made['id']}").json()["error"]["code"] == "TOKEN_NOT_FOUND"


def test_another_users_token_cannot_be_revoked(client):
    a = logged_in(client, "a@example.com")
    made = a.post("/api/tokens", json={}).json()
    b = logged_in(client, "b@example.com")
    r = b.delete(f"/api/tokens/{made['id']}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "TOKEN_NOT_FOUND"
    assert b.get("/api/tokens").json() == []
    assert McpClient(client, made["token"]).post("tools/list").status_code == 200  # still works
    assert b.delete("/api/tokens/not-a-uuid").json()["error"]["code"] == "TOKEN_NOT_FOUND"


def test_a_bearer_token_cannot_change_the_profile_or_manage_tokens(client):
    c = logged_in(client)
    token = c.post("/api/tokens", json={}).json()["token"]
    bearer = TestClient(client.app, headers={"Authorization": f"Bearer {token}"})
    for r in (bearer.get("/api/profile"),
              bearer.put("/api/profile", json={"diet": "veg", "allergens": [], "city": "Pune", "address": "x"}),
              bearer.get("/api/tokens"), bearer.post("/api/tokens", json={}),
              bearer.get("/api/cart"), bearer.post("/api/orders/preview", json={})):
        assert r.status_code == 401, r.request.url
    assert c.get("/api/profile").json()["profile"]["diet"] == "nonveg"
