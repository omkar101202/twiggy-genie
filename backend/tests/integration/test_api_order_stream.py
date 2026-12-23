"""Live tracking: GET /api/orders/:id/stream (server-sent events).

Inside a test the database clock stands still, so the real database shows what the stream sends and when
it closes; a scripted sequence of order states shows how it follows changes.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app.services import order_status
from app.services import orders as orders_service
from test_api_order_tracking import age, cancel, code, get, placed_order


def events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.split("\n\n"):
        lines = [l for l in block.splitlines() if l and not l.startswith(":") and not l.startswith("retry:")]
        if lines:
            fields = dict(l.split(": ", 1) for l in lines)
            out.append((fields["event"], json.loads(fields["data"])))
    return out


def stream(c, order_id):
    r = c.get(f"/api/orders/{order_id}/stream")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return r.text


@pytest.fixture
def short(monkeypatch):
    """A stream that closes after half a second and re-reads every tenth of one."""
    monkeypatch.setattr(order_status, "STREAM_SECONDS", 0.5)
    monkeypatch.setattr(order_status, "RECHECK_SECONDS", 0.1)


# --- what the stream sends ----------------------------------------------------------------------

def test_the_first_event_is_the_order_as_the_order_page_sees_it(client, conn, short):
    c, order, _ = placed_order(client, conn)
    body = stream(c, order["id"])
    got = events(body)
    assert got[0] == ("status", get(c, order["id"]))  # same view, nothing extra (no next_change_in)
    assert body.startswith("retry: 2000\n\n")  # the browser waits 2 s before reconnecting


def test_an_open_stream_says_reconnect_before_its_time_runs_out(client, conn, short):
    c, order, _ = placed_order(client, conn)
    body = stream(c, order["id"])
    assert [e for e, _ in events(body)] == ["status", "reconnect"]  # the clock stood still: no second status
    assert ": still here" in body  # kept alive between reads


def test_the_real_limit_is_under_four_minutes():
    assert order_status.STREAM_SECONDS < 4 * 60 and order_status.RECHECK_SECONDS <= 15


def test_a_delivered_order_ends_at_once(client, conn):
    c, order, _ = placed_order(client, conn)
    age(conn, order["id"], order["delivery_minutes"] + 1)
    assert events(stream(c, order["id"])) == [("status", get(c, order["id"])), ("end", {"status": "DELIVERED"})]


def test_a_cancelled_order_ends_at_once(client, conn):
    c, order, _ = placed_order(client, conn)
    assert cancel(c, order["id"]).status_code == 200
    got = events(stream(c, order["id"]))
    assert [(e, d["status"]) for e, d in got] == [("status", "CANCELLED"), ("end", "CANCELLED")]


# --- who may watch ------------------------------------------------------------------------------

def test_another_users_order_is_not_found_and_nothing_is_streamed(client, conn):
    _, order, _ = placed_order(client, conn)
    other = TestClient(client.app)
    other.post("/api/auth/signup", json={"email": "other@example.com", "password": "password 123"})
    r = other.get(f"/api/orders/{order['id']}/stream")
    assert r.status_code == 404 and code(r) == "ORDER_NOT_FOUND"
    assert r.headers["content-type"].startswith("application/json")


def test_logged_out_and_bad_ids_get_the_usual_errors(client, conn):
    _, order, _ = placed_order(client, conn)
    r = TestClient(client.app).get(f"/api/orders/{order['id']}/stream")
    assert r.status_code == 401 and code(r) == "NOT_AUTHENTICATED"
    c, _, _ = placed_order(client, conn, "track2@example.com")
    assert code(c.get("/api/orders/not-a-uuid/stream")) == "ORDER_NOT_FOUND"


# --- following changes (a scripted sequence of states) -------------------------------------------

def scripted(monkeypatch, states):
    """live_order returns these states in turn (the first one is the check before streaming)."""
    seq = iter(states)

    def fake(db, user_id, order_id):
        s = next(seq)
        if isinstance(s, Exception):
            raise s
        return {"status": s[0], "minutes_left": s[1], "can_cancel": s[0] in ("PLACED", "ACCEPTED"),
                "next_change_in": s[2], "id": order_id}
    monkeypatch.setattr(orders_service, "live_order", fake)


def test_each_change_is_sent_once_and_the_stream_ends_when_delivered(client, conn, monkeypatch, short):
    c, order, _ = placed_order(client, conn)
    scripted(monkeypatch, [("PLACED", 4, 0.01), ("PLACED", 4, 0.01), ("ACCEPTED", 4, 0.01),
                           ("ACCEPTED", 3, 0.01), ("OUT_FOR_DELIVERY", 1, 0.01), ("DELIVERED", 0, None)])
    got = events(stream(c, order["id"]))
    assert [(e, d.get("status"), d.get("minutes_left")) for e, d in got] == [
        ("status", "PLACED", 4), ("status", "ACCEPTED", 4), ("status", "ACCEPTED", 3),  # the countdown moves
        ("status", "OUT_FOR_DELIVERY", 1), ("status", "DELIVERED", 0), ("end", "DELIVERED", None)]


def test_a_cancel_made_elsewhere_shows_up_and_ends_the_stream(client, conn, monkeypatch, short):
    c, order, _ = placed_order(client, conn)
    scripted(monkeypatch, [("PLACED", 4, 60), ("CANCELLED", 0, None)])  # next stage far off: the recheck finds it
    got = events(stream(c, order["id"]))
    assert [e for e, _ in got] == ["status", "status", "end"] and got[1][1]["can_cancel"] is False


def test_a_failed_read_ends_with_a_friendly_error_and_no_details(client, conn, monkeypatch, short):
    c, order, _ = placed_order(client, conn)
    scripted(monkeypatch, [("PLACED", 4, 0.01), RuntimeError("psycopg: connection to server at 10.0.0.1 lost")])
    body = stream(c, order["id"])
    assert events(body)[-1] == ("error", {"error": {
        "code": "TRACKING_UNAVAILABLE", "message": "Live tracking stopped.",
        "next_step": "The page keeps checking your order every few seconds."}})
    assert "psycopg" not in body and "10.0.0.1" not in body
