"""Starts the FastAPI app: routes, error handlers, and the built frontend when it exists.

Run from backend/:  .venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8000
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.api import auth, cart, health, orders, profile, restaurants
from app.core import errors
from app.core.settings import REPO_ROOT

FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


class SinglePageApp(StaticFiles):
    """Serves the built React files. Page addresses such as /login or /signup get index.html,
    so refreshing any page works. /api/... and missing files (like /assets/x.js) stay 404."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            last_part = path.rsplit("/", 1)[-1]
            if exc.status_code != 404 or path.startswith("api") or "." in last_part:
                raise
            return await super().get_response("index.html", scope)


def create_app(serve_frontend: bool = True, frontend_dir: Path = FRONTEND_DIST) -> FastAPI:
    app = FastAPI(title="Twiggy Genie")
    errors.install(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    # After `npm run build`, the same server also serves the web page. In development, Vite serves it instead.
    # This mount catches every path, so it must stay last: all API routes are added above it.
    if serve_frontend and frontend_dir.is_dir():
        app.mount("/", SinglePageApp(directory=frontend_dir, html=True), name="frontend")
    return app


app = create_app()
