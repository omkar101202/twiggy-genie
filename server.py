"""Vercel's entry point: the same FastAPI app that runs locally from backend/ (app.main:app).

It serves /api/*, /mcp and the built React page (frontend/dist) from one function.
Locally, keep running uvicorn from backend/ as before.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app  # noqa: E402

__all__ = ["app"]
