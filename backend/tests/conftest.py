"""Shared by all tests: they never depend on the local .env's demo setting."""
import pytest

from app.core.settings import get_settings


@pytest.fixture(autouse=True)
def real_delivery_times(monkeypatch):
    """Demo mode is off unless a test turns it on with demo_mode(minutes)."""
    monkeypatch.setattr(get_settings(), "demo_delivery_minutes", None)


@pytest.fixture
def demo_mode(monkeypatch):
    def turn_on(minutes: int | None = 4):
        monkeypatch.setattr(get_settings(), "demo_delivery_minutes", minutes)
    return turn_on
