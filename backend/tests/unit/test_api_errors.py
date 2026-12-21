"""Every error uses {"error": {"code", "message", "next_step"}} and never leaks secrets, SQL or tracebacks."""
from fastapi.testclient import TestClient

from app.api.health import health_engine
from app.db.session import make_engine
from app.main import create_app

LEAKS = ("wrongpass", "nobody", "localhost", "Traceback", "SELECT", "psycopg", "sqlalchemy")


def _assert_error(r, status: int, code: str) -> None:
    assert r.status_code == status
    body = r.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "next_step"}
    assert body["error"]["code"] == code
    for leak in LEAKS:
        assert leak.lower() not in r.text.lower(), f"response leaks {leak!r}"


def test_wrong_database_url_gives_clean_503():
    app = create_app()
    bad = make_engine("postgresql+psycopg://nobody:wrongpass@localhost:1/nothing")
    app.dependency_overrides[health_engine] = lambda: bad
    _assert_error(TestClient(app).get("/api/health"), 503, "DATABASE_UNAVAILABLE")


def test_missing_database_url_gives_clean_503():
    app = create_app()
    app.dependency_overrides[health_engine] = lambda: None
    _assert_error(TestClient(app).get("/api/health"), 503, "DATABASE_NOT_CONFIGURED")


def test_unexpected_crash_is_generic_500():
    # Without the frontend mount, so the test-only route added below is reachable.
    app = create_app(serve_frontend=False)

    @app.get("/api/test-crash")
    def crash():
        raise RuntimeError("SELECT secret FROM x; postgresql://nobody:wrongpass@localhost/db")

    r = TestClient(app, raise_server_exceptions=False).get("/api/test-crash")
    _assert_error(r, 500, "INTERNAL_ERROR")
    assert "secret" not in r.text


def test_bad_input_names_the_field_without_echoing_the_value():
    app = create_app(serve_frontend=False)

    @app.get("/api/test-input")
    def needs_int(count: int):
        return {"count": count}

    r = TestClient(app).get("/api/test-input", params={"count": "wrongpass"})
    _assert_error(r, 422, "INVALID_INPUT")
    assert "count" in r.json()["error"]["message"]


def test_unknown_api_address_uses_the_error_format():
    _assert_error(TestClient(create_app()).get("/api/no-such-thing"), 404, "NOT_FOUND")
