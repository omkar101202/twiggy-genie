"""Database tests run in a fresh, randomly named schema that is dropped afterwards,
so they never touch existing tables. Set TEST_DATABASE_URL to a direct (non-pooled)
Postgres URL to run them; without it they are skipped and reported as skipped."""
import os
import secrets
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.core.settings import REPO_ROOT, normalise_db_url

BACKEND = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")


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

    The app's commits become savepoints, so nothing a test does is kept.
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
