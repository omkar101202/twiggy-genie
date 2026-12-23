"""A throwaway copy of the app for an eval run: a fresh schema on the test database (TEST_DATABASE_URL_DIRECT),
migrated and seeded like the tests do, served by uvicorn on a free local port, and dropped afterwards.
Eval users and orders therefore never touch twiggy_dev. The schema is named test_eval_..., so the usual
leftover-schema clean-up finds it if a run is killed.
"""
import contextlib
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2 as httpx
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from app.core.settings import REPO_ROOT, normalise_db_url
from app.db.seed import load_files, prepare, seed

BACKEND = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _with_search_path(url: str, schema: str) -> str:
    return url + ("&" if "?" in url else "?") + f"options=-csearch_path%3D{schema}"


@contextlib.contextmanager
def local_app(log_path: Path):
    """Yields the base URL of a fresh, seeded app. Never prints database URLs."""
    load_dotenv(REPO_ROOT / ".env")
    url = os.environ.get("TEST_DATABASE_URL_DIRECT") or os.environ.get("TEST_DATABASE_URL")
    if not url:
        raise SystemExit("Set TEST_DATABASE_URL_DIRECT in .env, or pass --base-url to run against a server.")
    schema = "test_eval_" + secrets.token_hex(4)
    admin = create_engine(normalise_db_url(url))
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    process = None
    try:
        engine = create_engine(normalise_db_url(url), connect_args={"options": f"-csearch_path={schema}"})
        cfg = Config(str(BACKEND / "alembic.ini"))
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            seed(conn, prepare(*load_files()))
        engine.dispose()

        port = _free_port()
        app_url = _with_search_path(url, schema)
        env = {**os.environ, "DATABASE_URL": app_url, "DATABASE_URL_DIRECT": app_url, "EVAL_TOKEN_ENABLED": "true"}
        log = open(log_path, "w", encoding="utf-8")
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port),
                                    "--log-level", "warning"], cwd=BACKEND, env=env, stdout=log, stderr=log)
        base = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 60
        while True:
            try:
                if httpx.get(f"{base}/api/health", timeout=5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if process.poll() is not None or time.monotonic() > deadline:
                raise SystemExit(f"The local app didn't start; see {log_path}")
            time.sleep(0.5)
        yield base
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()
