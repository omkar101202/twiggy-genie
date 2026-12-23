"""Helpers for streamed responses (server-sent events): the event format and short database sessions.

A stream can stay open for minutes, so it never holds a database connection: each read opens its own
transaction in a worker thread and closes it straight away.
"""
import json

import anyio
import anyio.to_thread

from app.mcp_server.db import session

HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


async def run_in_db(app, work):
    """Runs work(db) in its own transaction, in a worker thread."""
    def run():
        with session(app) as db:
            return work(db)
    return await anyio.to_thread.run_sync(run)
