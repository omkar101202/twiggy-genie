"""Starts the FastAPI app: routes, error handlers, the MCP server at /mcp, and the built frontend when it exists.

Run from backend/:  .venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8000
"""
import contextlib
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.api import auth, cart, chat, health, orders, profile, restaurants, suggestions, tokens
from app.api import eval as eval_api
from app.core import errors
from app.mcp_server import server as mcp_server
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
    holder: dict = {}

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        # The MCP server runs inside the app's lifespan; it keeps nothing between requests (stateless).
        async with holder["mcp_manager"].run():
            yield

    app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
    errors.install(app)
    mcp_handler, holder["mcp_manager"] = mcp_server.build(app)
    # Both spellings answer directly: a redirect can make clients drop the Authorization header.
    for path in ("/mcp", "/mcp/"):
        app.add_route(path, mcp_handler, methods=["GET", "POST", "DELETE"], include_in_schema=False)
    app.include_router(eval_api.router)
    app.include_router(tokens.router)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.include_router(suggestions.router)
    # After `npm run build`, the same server also serves the web page. In development, Vite serves it instead.
    # This mount catches every path, so it must stay last: all API routes are added above it.
    if serve_frontend and frontend_dir.is_dir():
        app.mount("/", SinglePageApp(directory=frontend_dir, html=True), name="frontend")
    return app


app = create_app()
