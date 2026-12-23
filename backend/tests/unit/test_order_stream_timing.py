"""When the live order stream reads the order again."""
import pytest
# --- the live stream's timing (GET /api/orders/:id/stream) -------------------------------------------

def test_seconds_to_the_next_stage_and_none_when_finished():
    from datetime import datetime, timedelta, timezone
    from app.services.order_status import seconds_to_next_change
    t0 = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    at = lambda s: t0 + timedelta(seconds=s)  # noqa: E731
    assert seconds_to_next_change(t0, 30, None, at(0)) == 180  # ACCEPTED at 10% of 30 min
    assert seconds_to_next_change(t0, 30, None, at(200)) == 160  # PREPARING at 6 min
    assert seconds_to_next_change(t0, 30, None, at(1799)) == 1  # DELIVERED at 30 min
    assert seconds_to_next_change(t0, 30, None, at(1800)) is None
    assert seconds_to_next_change(t0, 30, at(60), at(70)) is None  # cancelled


def test_the_stream_sleeps_until_the_next_stage_a_recheck_or_its_end():
    from app.services.order_status import RECHECK_SECONDS, stream_wait
    assert stream_wait(3, 200) == pytest.approx(3.2)  # just after the stage starts
    assert stream_wait(500, 200) == RECHECK_SECONDS  # a cancel elsewhere shows up within 15 s
    assert stream_wait(500, 4) == 4  # never past the end of the stream
    assert stream_wait(None, 200) == RECHECK_SECONDS
    assert stream_wait(0, 0) == 0.05  # never a busy loop
