"""Sign up, log in, log out, sessions and login limits, through the real API on the test database."""
import logging
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import SESSION_COOKIE
from app.auth.service import LOGIN_ATTEMPTS_PER_MINUTE
from app.auth.tokens import hash_token
from app.core.settings import get_settings

PASSWORD = "correct horse 42"


def signup(client, email="Asha@Example.com", password=PASSWORD):
    return client.post("/api/auth/signup", json={"email": email, "password": password})


def login(client, email="asha@example.com", password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def error_code(r):
    return r.json()["error"]["code"]


# --- sign up -----------------------------------------------------------------

def test_signup_logs_in_and_me_returns_the_user(client):
    r = signup(client)
    assert r.status_code == 201
    assert r.json()["user"]["email"] == "asha@example.com"
    assert client.cookies.get(SESSION_COOKIE)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "asha@example.com"


def test_email_is_saved_in_lowercase(client, conn):
    signup(client, email="  MiXeD@Example.COM ")
    assert conn.execute(text("SELECT email FROM users")).scalars().all() == ["mixed@example.com"]


def test_duplicate_email_is_refused_whatever_its_case(client):
    assert signup(client, email="asha@example.com").status_code == 201
    r = signup(TestClient(client.app), email="ASHA@example.com")
    assert r.status_code == 409
    assert error_code(r) == "EMAIL_TAKEN"


def test_password_is_stored_only_as_an_argon2_hash(client, conn):
    signup(client)
    stored = conn.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored.startswith("$argon2")
    assert PASSWORD not in stored


def test_session_token_is_stored_only_as_a_hash(client, conn):
    signup(client)
    raw = client.cookies.get(SESSION_COOKIE)
    stored = conn.execute(text("SELECT token_hash FROM sessions")).scalars().all()
    assert stored == [hash_token(raw)]
    assert raw not in stored


def test_password_length_limits(client):
    assert error_code(signup(client, email="a@x.com", password="x" * 7)) == "PASSWORD_TOO_SHORT"
    assert error_code(signup(client, email="b@x.com", password="x" * 129)) == "PASSWORD_TOO_LONG"
    assert signup(client, email="c@x.com", password="x" * 8).status_code == 201
    assert signup(TestClient(client.app), email="d@x.com", password="x" * 128).status_code == 201


def test_invalid_email_is_refused(client):
    for bad in ["", "no-at-sign", "a@b", "a b@c.com", "x" * 250 + "@x.com"]:
        assert error_code(signup(client, email=bad)) == "INVALID_EMAIL", bad


def test_missing_fields_never_echo_the_password(client):
    r = client.post("/api/auth/signup", json={"email": 5, "password": "secret value 99", "extra": True})
    r2 = client.post("/api/auth/signup", json={"password": "secret value 99"})
    for resp in (r, r2):
        assert resp.status_code == 422
        assert error_code(resp) == "INVALID_INPUT"
        assert "secret value 99" not in resp.text


# --- cookie ------------------------------------------------------------------

def test_cookie_is_httponly_samesite_lax_and_not_secure_locally(client):
    header = signup(client).headers["set-cookie"].lower()
    assert "httponly" in header
    assert "samesite=lax" in header
    assert "path=/" in header
    assert "secure" not in header


def test_cookie_is_secure_when_the_setting_says_so(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "session_cookie_secure", True)
    assert "secure" in signup(client).headers["set-cookie"].lower()


# --- log in ------------------------------------------------------------------

def test_login_works_with_any_email_case(client):
    signup(client)
    fresh = TestClient(client.app)
    r = login(fresh, email="ASHA@EXAMPLE.COM")
    assert r.status_code == 200
    assert fresh.get("/api/auth/me").status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(client):
    signup(client)
    wrong_password = login(TestClient(client.app), password="not the password")
    unknown_email = login(TestClient(client.app), email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert error_code(wrong_password) == "INVALID_CREDENTIALS"


def test_eleventh_login_attempt_in_a_minute_is_refused_even_with_the_right_password(client):
    signup(client)
    other = TestClient(client.app)
    for _ in range(LOGIN_ATTEMPTS_PER_MINUTE):
        assert login(other, password="wrong password").status_code == 401
    r = login(other, email="Asha@Example.com")  # right password, other case: same email, same count
    assert r.status_code == 429
    assert error_code(r) == "RATE_LIMITED"


def test_login_limit_is_per_email_not_per_client(client):
    signup(client, email="first@example.com")
    signup(TestClient(client.app), email="second@example.com")
    same_client = TestClient(client.app)
    for _ in range(LOGIN_ATTEMPTS_PER_MINUTE + 1):
        login(same_client, email="first@example.com", password="wrong password")
    assert login(same_client, email="second@example.com").status_code == 200


# --- sessions and log out ----------------------------------------------------

def test_me_without_a_cookie_is_refused(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert error_code(r) == "NOT_AUTHENTICATED"


def test_logout_deletes_the_session_from_the_database(client, conn):
    signup(client)
    raw = client.cookies.get(SESSION_COOKIE)
    assert client.post("/api/auth/logout").status_code == 200
    assert conn.execute(text("SELECT count(*) FROM sessions")).scalar_one() == 0
    # Someone who kept a copy of the old cookie is refused too.
    copy = TestClient(client.app, cookies={SESSION_COOKIE: raw})
    assert copy.get("/api/auth/me").status_code == 401


def test_logout_without_a_session_is_harmless(client):
    assert client.post("/api/auth/logout").status_code == 200


def test_expired_session_is_refused(client, conn):
    signup(client)
    raw = client.cookies.get(SESSION_COOKIE)
    past = datetime.now(timezone.utc) - timedelta(days=1)
    conn.execute(text("UPDATE sessions SET created_at = :c, expires_at = :e"),
                 {"c": past - timedelta(days=1), "e": past})
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert error_code(r) == "NOT_AUTHENTICATED"
    assert raw  # the browser still sends it; the server refuses it


def test_unknown_token_is_refused(client):
    stranger = TestClient(client.app, cookies={SESSION_COOKIE: "tws_made-up-token"})
    assert stranger.get("/api/auth/me").status_code == 401


# --- nothing secret in the logs ----------------------------------------------

def test_passwords_cookies_and_tokens_never_reach_the_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    signup(client)
    token = client.cookies.get(SESSION_COOKIE)
    login(TestClient(client.app), password="a wrong password 7")
    login(TestClient(client.app))
    client.get("/api/auth/me")
    client.post("/api/auth/logout")
    logged = caplog.text
    for secret in (PASSWORD, "a wrong password 7", token, hash_token(token)):
        assert secret not in logged
