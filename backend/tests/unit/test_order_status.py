"""The single lifecycle rule: status, timeline, minutes left and cancellability from the clock."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services.order_status import status_of

PLACED = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def at(minutes, eta=40, cancelled_after=None):
    cancelled = PLACED + timedelta(minutes=cancelled_after) if cancelled_after is not None else None
    return status_of(PLACED, eta, cancelled, PLACED + timedelta(minutes=minutes))


@pytest.mark.parametrize("minute, status", [
    (0, "PLACED"), (3.99, "PLACED"),
    (4, "ACCEPTED"), (7.99, "ACCEPTED"),                 # 10% of 40
    (8, "PREPARING"), (23.99, "PREPARING"),              # 20%
    (24, "OUT_FOR_DELIVERY"), (39.99, "OUT_FOR_DELIVERY"),  # 60%
    (40, "DELIVERED"), (500, "DELIVERED"),               # 100%
])
def test_status_follows_the_10_20_60_100_split(minute, status):
    assert at(minute)["status"] == status


@pytest.mark.parametrize("minute, can", [(0, True), (7.99, True), (8, False), (30, False), (45, False)])
def test_cancel_only_in_placed_or_accepted(minute, can):
    assert at(minute)["can_cancel"] is can


def test_timeline_has_every_stage_with_its_time_and_whether_it_was_reached():
    s = at(10)
    assert [t["status"] for t in s["timeline"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert [t["reached"] for t in s["timeline"]] == [True, True, True, False, False]
    assert s["timeline"][3]["at"] == (PLACED + timedelta(minutes=24)).isoformat()


def test_minutes_left_rounds_up_and_stops_at_zero():
    assert at(0)["minutes_left"] == 40
    assert at(30.5)["minutes_left"] == 10
    assert at(40)["minutes_left"] == 0
    assert at(90)["minutes_left"] == 0


def test_a_cancelled_order_is_cancelled_with_a_short_timeline():
    s = at(30, cancelled_after=5)
    assert s["status"] == "CANCELLED" and s["can_cancel"] is False and s["minutes_left"] == 0
    assert [t["status"] for t in s["timeline"]] == ["PLACED", "ACCEPTED", "CANCELLED"]


def test_demo_mode_uses_the_demo_time(demo_mode):
    demo_mode(4)
    s = at(1, eta=40)  # 1 of 4 minutes = 25%
    assert s["status"] == "PREPARING" and s["delivery_minutes"] == 4 and s["demo_mode"] is True
    assert s["minutes_left"] == 3
    assert s["timeline"][-1]["at"] == (PLACED + timedelta(minutes=4)).isoformat()
    assert at(4, eta=40)["status"] == "DELIVERED"


def test_demo_mode_off_uses_the_real_eta(demo_mode):
    demo_mode(None)
    s = at(1, eta=40)
    assert s["status"] == "PLACED" and s["delivery_minutes"] == 40 and s["demo_mode"] is False
    demo_mode(0)  # 0 also means off
    assert at(1, eta=40)["demo_mode"] is False
