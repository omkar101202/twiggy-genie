"""Starts the FastAPI app: routes, error handlers, and the built frontend when it exists.

Run from backend/:  .venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.core import errors
from app.core.settings import REPO_ROOT

FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


def create_app(serve_frontend: bool = True) -> FastAPI:
    app = FastAPI(title="Twiggy Genie")
    errors.install(app)
    app.include_router(health.router)
    # After `npm run build`, the same server also serves the web page. In development, Vite serves it instead.
    # This mount catches every path, so it must stay last: all API routes are added above it.
    if serve_frontend and FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


app = create_app()
