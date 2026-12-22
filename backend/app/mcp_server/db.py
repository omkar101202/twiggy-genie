"""Database sessions for MCP calls: the same get_db as the REST routes (one transaction, committed on
success, rolled back on error). Tests replace get_db through app.dependency_overrides, and MCP follows."""
from contextlib import contextmanager

from fastapi import FastAPI

from app.db.session import get_db


def session(app: FastAPI):
    provider = app.dependency_overrides.get(get_db, get_db)
    return contextmanager(provider)()
