"""Bearer-token check for /mcp, on every request, before the MCP server sees it.

A missing, wrong, revoked or expired token gets HTTP 401 with the usual error body (the same answer
for all of them, so nobody learns which tokens exist). The raw token is never logged.
The token's user id goes into the request scope, where the tools read it.
"""
import logging

import anyio.to_thread
from fastapi import FastAPI
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import error_body
from app.core.settings import get_settings
from app.genie.mcp_client import INTERNAL_HOST
from app.mcp_server.db import session
from app.services import tokens

USER_KEY = "twiggy.user_id"
log = logging.getLogger("twiggy.mcp")


def _bearer(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, raw = value.decode("latin-1").partition(" ")
            return raw.strip() if scheme.lower() == "bearer" and raw.strip() else None
    return None


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return None


VERCEL_SUFFIX = ".vercel.app"  # Vercel's own addresses for this project (live domain, deployment URLs)


def _clean_entry(entry: str) -> str:
    """An MCP_ALLOWED_HOSTS entry as a bare host: "https://x.vercel.app/" and "x.vercel.app" are the same."""
    entry = entry.strip().strip("\"'").lower()
    entry = entry.split("://", 1)[-1]
    return entry.split("/", 1)[0]


def _host_allowed(host: str, allowed: list[str]) -> bool:
    """Exact match, or "name:*" for any port (case-insensitive), or one of Vercel's own addresses."""
    host = host.lower()
    entries = {_clean_entry(a) for a in allowed}
    base, colon, port = host.rpartition(":")
    if host in entries or bool(colon and port.isdigit() and f"{base}:*" in entries):
        return True
    name = base if colon and port.isdigit() else host
    return name.endswith(VERCEL_SUFFIX) and len(name) > len(VERCEL_SUFFIX)


def seen_hosts(scope: Scope) -> list[str]:
    """X-Forwarded-Host (first value, the address the client used behind Vercel's proxy), then Host."""
    forwarded = (_header(scope, b"x-forwarded-host") or "").split(",")[0].strip()
    return [h for h in (forwarded, (_header(scope, b"host") or "").strip()) if h]


def public_host(scope: Scope, allowed: list[str]) -> str | None:
    """The address the client used, if it is allowed, else None.

    Allowed: an entry of MCP_ALLOWED_HOSTS (written with or without https:// and a final /), with any port
    for "name:*" entries, or one of Vercel's own *.vercel.app addresses. Behind Vercel's proxy the Host the
    app sees may differ from the public domain, so X-Forwarded-Host is tried first. Only checked after a
    valid bearer token, which is what protects /mcp; anything else gets 421."""
    for candidate in seen_hosts(scope):
        if _host_allowed(candidate, allowed):
            return candidate
    return None


def _with_host(scope: Scope, host: str) -> Scope:
    headers = [(k, v) for k, v in scope.get("headers", []) if k != b"host"]
    return {**scope, "headers": [(b"host", host.encode("latin-1")), *headers]}


def _unauthorised(code: str, message: str) -> JSONResponse:
    return JSONResponse(error_body(code, message, "Create a token on the Profile page and send it as "
                                                  "\"Authorization: Bearer <token>\"."),
                        status_code=401, headers={"WWW-Authenticate": 'Bearer realm="twiggy"'})


class RequireToken:
    def __init__(self, app: FastAPI, inner: ASGIApp):
        self.app = app
        self.inner = inner

    def _user_id(self, raw: str):
        with session(self.app) as db:
            user = tokens.user_for_token(db, raw)
            return user.id if user else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        raw = _bearer(scope)
        if raw is None:
            await _unauthorised("TOKEN_MISSING", "This needs an access token.")(scope, receive, send)
            return
        try:
            user_id = await anyio.to_thread.run_sync(self._user_id, raw)
        except Exception as e:  # e.g. the database is down; never show details
            log.error("MCP token check failed: %s", type(e).__name__)
            await JSONResponse(error_body("SERVICE_UNAVAILABLE", "The service can't be reached right now.",
                                          "Try again in a minute."), status_code=503)(scope, receive, send)
            return
        if user_id is None:
            await _unauthorised("TOKEN_INVALID", "That access token is not valid: it is wrong, revoked or expired.")(
                scope, receive, send)
            return
        scope[USER_KEY] = user_id
        # Only after a valid token. Genie's in-process calls use INTERNAL_HOST and pass the SDK check as before.
        if _header(scope, b"host") != INTERNAL_HOST:
            if public_host(scope, get_settings().allowed_hosts) is None:
                seen = " / ".join(h[:100] for h in seen_hosts(scope)) or "none"
                log.warning("MCP refused host: %s", seen)
                await JSONResponse(error_body(
                    "HOST_NOT_ALLOWED", f"This address is not allowed for MCP (host seen: {seen}).",
                    "Use the site's own address, or add it to MCP_ALLOWED_HOSTS."), status_code=421)(
                    scope, receive, send)
                return
            # This app has decided the address is fine; tell the SDK's own Host check so.
            scope = _with_host(scope, INTERNAL_HOST)
        await self.inner(scope, receive, send)
