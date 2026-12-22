"""POST /api/eval/token, the judges' contract: a fresh user with exactly the posted profile, and a token."""
from decimal import Decimal

from sqlalchemy import text

from app.core.settings import get_settings
from tests.conftest import McpClient


def profile_of(conn):
    return conn.execute(text(
        "SELECT u.is_eval, u.password_hash, p.diet, p.allergens, p.city, p.default_budget, p.address, p.lat, p.lng "
        "FROM users u JOIN profiles p ON p.user_id = u.id ORDER BY u.created_at DESC, u.email LIMIT 1")).one()


def post(client, **body):
    return client.post("/api/eval/token", json=body)


def test_creates_a_user_with_exactly_the_posted_profile(client, conn):
    r = post(client, diet="jain", allergens=["Peanuts", "dairy"], city="Bengaluru", budget=500)
    assert r.status_code == 200 and set(r.json()) == {"token"} and r.json()["token"].startswith("twt_")
    row = profile_of(conn)
    assert row.is_eval and row.diet == "jain" and sorted(row.allergens) == ["dairy", "peanut"]
    assert row.city == "Bengaluru" and row.default_budget == 500
    centre = conn.execute(text("SELECT round(avg(lat), 5), round(avg(lng), 5) FROM restaurants "
                               "WHERE city = 'Bengaluru'")).one()
    assert (row.lat, row.lng) == (Decimal(centre[0]), Decimal(centre[1]))
    assert "Bengaluru" in row.address


def test_missing_budget_means_no_budget(client, conn):
    assert post(client, diet="veg", allergens=[], city="Pune").status_code == 200
    assert profile_of(conn).default_budget is None


def test_every_call_makes_a_new_user(client, conn):
    before = conn.execute(text("SELECT count(*) FROM users")).scalar_one()
    tokens = {post(client, diet="veg", allergens=[], city="Pune").json()["token"] for _ in range(3)}
    assert len(tokens) == 3
    assert conn.execute(text("SELECT count(*) FROM users")).scalar_one() == before + 3


def test_unknown_allergens_are_kept_and_bangalore_is_bengaluru(client, conn):
    assert post(client, diet="nonveg", allergens=["kiwi"], city="bangalore").status_code == 200
    row = profile_of(conn)
    assert row.allergens == ["kiwi"] and row.city == "Bengaluru"


def test_the_token_works_at_mcp_and_sees_that_profile(client):
    token = post(client, diet="veg", allergens=["peanut"], city="Pune").json()["token"]
    found = McpClient(client, token).ok("search_restaurants")
    assert found["city"] == "Pune"
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"]
               for r in found["restaurants"] for d in r["dishes"])


def test_bad_profiles_are_refused_and_leave_nothing_behind(client, conn):
    before = conn.execute(text("SELECT count(*) FROM users")).scalar_one()
    for body, code in [({"diet": "vegan", "allergens": [], "city": "Pune"}, "INVALID_PROFILE"),
                       ({"diet": "veg", "allergens": [], "city": "Atlantis"}, "INVALID_PROFILE"),
                       ({"diet": "veg", "allergens": [], "city": "Pune", "budget": 0}, "INVALID_PROFILE"),
                       ({"diet": "veg", "allergens": "peanut", "city": "Pune"}, "INVALID_INPUT"),
                       ({"allergens": [], "city": "Pune"}, "INVALID_INPUT")]:
        r = client.post("/api/eval/token", json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == code, body
    assert conn.execute(text("SELECT count(*) FROM users")).scalar_one() == before


def test_eval_users_cannot_log_in_with_a_password(client, conn):
    post(client, diet="veg", allergens=[], city="Pune")
    email = conn.execute(text("SELECT email FROM users WHERE is_eval ORDER BY created_at DESC LIMIT 1")).scalar_one()
    for password in ("", "!eval-user-no-password", "password 123"):
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code in (401, 422)


def test_at_least_60_calls_a_minute_are_allowed(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "eval_token_rate_per_minute", 5)  # a lower setting can't go below 60
    for _ in range(60):
        assert post(client, diet="veg", allergens=[], city="Pune").status_code == 200
    r = post(client, diet="veg", allergens=[], city="Pune")
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"


def test_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "eval_token_enabled", False)
    r = post(client, diet="veg", allergens=[], city="Pune")
    assert r.status_code == 403 and r.json()["error"]["code"] == "EVAL_TOKENS_DISABLED"
