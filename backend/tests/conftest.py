"""Shared by all tests (unit, integration and traps).

Database tests run in a fresh, randomly named schema that is dropped afterwards, so they never touch
existing tables. Set TEST_DATABASE_URL to a direct (non-pooled) Postgres URL to run them; without it
they are skipped and reported as skipped. Tests never depend on the local .env's demo or host settings.
"""
import os
import secrets
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.core.settings import REPO_ROOT, get_settings, normalise_db_url

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")


@pytest.fixture(autouse=True)
def fixed_settings(monkeypatch):
    """Demo mode off (a test turns it on with demo_mode), and the test client's host allowed at /mcp."""
    s = get_settings()
    monkeypatch.setattr(s, "demo_delivery_minutes", None)
    monkeypatch.setattr(s, "mcp_allowed_hosts", "localhost:*,127.0.0.1:*,testserver")
    monkeypatch.setattr(s, "eval_token_enabled", True)
    monkeypatch.setattr(s, "eval_token_rate_per_minute", 120)


@pytest.fixture
def demo_mode(monkeypatch):
    def turn_on(minutes: int | None = 4):
        monkeypatch.setattr(get_settings(), "demo_delivery_minutes", minutes)
    return turn_on


# --- database ---------------------------------------------------------------------------------

@pytest.fixture(scope="session")
def engine():
    # The direct URL is preferred: Neon's pooler does not accept the search_path startup option.
    url = os.environ.get("TEST_DATABASE_URL_DIRECT") or os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL_DIRECT / TEST_DATABASE_URL is not set; database rule tests did not run")
    schema = "test_" + secrets.token_hex(4)
    admin = create_engine(normalise_db_url(url))
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    eng = create_engine(normalise_db_url(url), connect_args={"options": f"-csearch_path={schema}"})
    cfg = Config(str(BACKEND / "alembic.ini"))
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture(scope="session")
def seeded(engine):
    from app.db.seed import load_files, prepare, seed
    with engine.begin() as conn:
        seed(conn, prepare(*load_files()))
    return engine


@pytest.fixture
def conn(seeded):
    """A connection whose work is rolled back after each test."""
    with seeded.connect() as c:
        tx = c.begin()
        try:
            yield c
        finally:
            tx.rollback()


@pytest.fixture
def client(conn):
    """An API client whose requests all run inside the test's transaction.

    The app's commits become savepoints, so nothing a test does is kept. The client runs the app's
    lifespan, so /mcp works through it.
    """
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from app.db.session import get_db
    from app.main import create_app

    def test_db():
        db = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app = create_app(serve_frontend=False)
    app.dependency_overrides[get_db] = test_db
    with TestClient(app) as c:
        yield c


# --- MCP --------------------------------------------------------------------------------------

class McpClient:
    """Talks JSON-RPC to /mcp through the test client, with one bearer token."""

    def __init__(self, http, token: str | None, path: str = "/mcp"):
        self.http, self.token, self.path, self._id = http, token, path, 0

    def post(self, method: str, params: dict | None = None, headers: dict | None = None):
        self._id += 1
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        body = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            body["params"] = params
        return self.http.post(self.path, json=body, headers={**h, **(headers or {})})

    def rpc(self, method: str, params: dict | None = None) -> dict:
        r = self.post(method, params)
        assert r.status_code == 200, r.text
        return r.json()

    def tools(self) -> list[dict]:
        return self.rpc("tools/list")["result"]["tools"]

    def call(self, name: str, **arguments) -> dict:
        """The tool result: {"content", "structuredContent", "isError"}. Fails on a protocol error."""
        reply = self.rpc("tools/call", {"name": name, "arguments": arguments})
        assert "result" in reply, reply
        return reply["result"]

    def ok(self, name: str, **arguments) -> dict:
        result = self.call(name, **arguments)
        assert not result.get("isError"), result
        assert result["content"][0]["type"] == "text" and result["content"][0]["text"]
        return result["structuredContent"]

    def refused(self, name: str, **arguments) -> dict:
        result = self.call(name, **arguments)
        assert result.get("isError") is True, result
        return result["structuredContent"]["error"]


@pytest.fixture
def eval_mcp(client):
    """eval_mcp(diet=..., allergens=..., city=..., budget=...) -> McpClient for a fresh eval user."""
    def make(diet="nonveg", allergens=(), city="Mumbai", budget=None):
        body = {"diet": diet, "allergens": list(allergens), "city": city}
        if budget is not None:
            body["budget"] = budget
        r = client.post("/api/eval/token", json=body)
        assert r.status_code == 200, r.text
        return McpClient(client, r.json()["token"])
    return make
