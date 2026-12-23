"""Builds the MCP server and the ASGI handler mounted at /mcp (and /mcp/, so there is no redirect).

- Official Python SDK (mcp 2.4.0), stateless Streamable HTTP with JSON responses: one request in,
  one answer out, nothing kept between requests, so any copy of the app on Vercel can answer.
- Exactly the eight tools in tools.py.
- Host header checked against MCP_ALLOWED_HOSTS (DNS rebinding protection), plus Genie's fixed
  in-process address (genie/mcp_client.INTERNAL_HOST), so Genie works on any site address.
- Protocol errors only for broken input (bad arguments, unknown tool) and a missing token (auth.py).
  Refusals from the rules are normal tool results marked isError (results.py). An unexpected crash is
  a plain INTERNAL_ERROR result: no exception text, SQL or stack trace ever reaches the client.
"""
import logging

from fastapi import FastAPI
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp, StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS
from pydantic import ValidationError

from app.core.settings import get_settings
from app.genie.mcp_client import INTERNAL_HOST
from app.mcp_server import results, tools
from app.mcp_server.auth import RequireToken

log = logging.getLogger("twiggy.mcp")

INSTRUCTIONS = (
    "Twiggy food ordering for one signed-in user. Money is whole rupees, times are minutes. The user's diet and "
    "allergens are applied automatically and can't be changed here. Flow: search_restaurants or get_menu, "
    "add_to_cart, preview_order, show the preview to the user, and call place_order only after a clear yes. "
    "Never swap in a different dish without asking. Refusals come back as results with error.code, "
    "error.message and error.next_step: follow next_step."
)


class TwiggyMCP(MCPServer):
    """MCPServer with our error policy for tools/call (see the module docstring)."""

    async def _handle_call_tool(self, ctx, params):
        context = Context(request_context=ctx, mcp_server=self, input_params=params, subscriptions=self._subscriptions)
        try:
            return await self.call_tool(params.name, params.arguments or {}, context)
        except MCPError:
            raise
        except ToolError as exc:
            if isinstance(exc, UnexpectedToolError):
                log.error("MCP tool %r crashed: %s", params.name, type(exc.__cause__).__name__)
                return results.internal_error()
            if isinstance(exc.__cause__, ValidationError):
                # Field names only, never the values sent.
                fields = sorted({".".join(str(p) for p in e["loc"]) or "arguments" for e in exc.__cause__.errors()})
                raise MCPError(code=INVALID_PARAMS, message=f"Invalid arguments: {', '.join(fields)}.") from None
            if params.name not in tools.TOOL_NAMES:
                raise MCPError(code=INVALID_PARAMS, message="Unknown tool.") from None
            log.error("MCP tool %r failed: %s", params.name, type(exc).__name__)
            return results.internal_error()
        except Exception as exc:
            log.error("MCP tool %r crashed: %s", params.name, type(exc).__name__)
            return results.internal_error()


def build(app: FastAPI) -> tuple[RequireToken, StreamableHTTPSessionManager]:
    """Returns the /mcp handler and the session manager, whose run() must wrap the app's lifespan."""
    mcp = TwiggyMCP(name="twiggy", title="Twiggy Genie", version="1.0", instructions=INSTRUCTIONS, log_level="WARNING")
    tools.register(mcp, app)
    hosts = get_settings().allowed_hosts
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        # Genie's in-process address is always accepted; outside clients need a host in MCP_ALLOWED_HOSTS.
        # The bearer token is checked either way.
        allowed_hosts=[*hosts, INTERNAL_HOST],
        allowed_origins=[f"{scheme}://{h}" for h in hosts for scheme in ("http", "https")],
    )
    mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)
    manager = mcp.session_manager
    return RequireToken(app, StreamableHTTPASGIApp(manager)), manager
