"""Genie calls the real /mcp endpoint, in-process, with the turn's internal key. It goes through the same
token check, argument validation and tools as any outside assistant, so it has no private way in.

Confirmation ids never leave this client: they are removed from the data and the text the model and the
trace see, and kept only in ToolOutcome.secret for the code that places an order after a yes.
"""
import json
import re
from dataclasses import dataclass

import httpx2 as httpx

# What the model may call. place_order is never here: only code places an order, after a clear yes.
# cancel_order and replacing the cart only record a request; code runs them after a yes (genie/loop.py).
GENIE_TOOLS = ("search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "track_order",
               "cancel_order")
CART_TOOLS = ("add_to_cart", "view_cart")
_CONFIRMATION_ID = re.compile(r"cf_[A-Za-z0-9_-]+")
HIDDEN = "(kept by Genie)"
# Genie's calls never leave the process, so they use this fixed address, which /mcp always accepts
# (mcp_server/server.py). The public site address and MCP_ALLOWED_HOSTS never matter for Genie.
INTERNAL_HOST = "genie.internal"


class ToolsUnavailable(Exception):
    """/mcp didn't answer properly (e.g. the key was refused). Never shown to the user."""


@dataclass
class ToolOutcome:
    ok: bool
    data: dict  # structured result, confirmation id removed; {"error": {...}} when refused
    summary: str  # the tool's short text, confirmation id removed
    secret: str | None = None  # the confirmation id from preview_order, for code only

    @property
    def code(self) -> str | None:
        return None if self.ok else (self.data.get("error") or {}).get("code")

    @property
    def message(self) -> str:
        return (self.data.get("error") or {}).get("message", "")


def refused(code: str, message: str, next_step: str) -> ToolOutcome:
    error = {"code": code, "message": message, "next_step": next_step}
    return ToolOutcome(False, {"error": error}, f"Refused ({code}): {message} Next step: {next_step}")


def _hide(text: str) -> str:
    return _CONFIRMATION_ID.sub(HIDDEN, text or "")


class McpToolClient:
    def __init__(self, app, token: str, allowed: tuple[str, ...] = GENIE_TOOLS):
        self.allowed = allowed
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{INTERNAL_HOST}",
                                      timeout=30,
                                      headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/json, text/event-stream"})
        self._id = 0

    async def aclose(self) -> None:
        await self.http.aclose()

    async def _rpc(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        body = {"jsonrpc": "2.0", "id": self._id, "method": method, **({"params": params} if params else {})}
        try:
            r = await self.http.post("/mcp", json=body)
        except httpx.HTTPError as e:
            raise ToolsUnavailable(type(e).__name__) from None
        if r.status_code != 200:
            raise ToolsUnavailable(f"HTTP {r.status_code}")
        return r.json()

    async def function_specs(self) -> list[dict]:
        """The allowed tools, as the model sees them: name, description and the published input schema."""
        listed = (await self._rpc("tools/list"))["result"]["tools"]
        return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                  "parameters": t["inputSchema"]}}
                for t in listed if t["name"] in self.allowed]

    async def call(self, name: str, raw_arguments: str) -> ToolOutcome:
        """A call the model asked for: only allowed tools, arguments as the model wrote them."""
        if name not in self.allowed:
            return refused("TOOL_NOT_AVAILABLE", f"There is no tool called {name[:40]!r} here.",
                           "Use only the tools you were given.")
        try:
            arguments = json.loads(raw_arguments or "{}")
        except ValueError:
            arguments = None
        if not isinstance(arguments, dict):
            return refused("INVALID_ARGUMENTS", "The arguments were not a JSON object.", "Call the tool again.")
        return await self.run(name, arguments)

    async def run(self, name: str, arguments: dict) -> ToolOutcome:
        """Any of the eight tools. Code uses this directly, e.g. place_order after a clear yes."""
        reply = await self._rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in reply:  # protocol error: bad arguments; the message names fields, never values
            return refused("INVALID_ARGUMENTS", str(reply["error"].get("message", "Invalid arguments."))[:200],
                           "Fix the arguments and call the tool again.")
        result = reply["result"]
        data = dict(result.get("structuredContent") or {})
        secret = data.pop("confirmation_id", None)
        summary = result["content"][0]["text"] if result.get("content") else ""
        return ToolOutcome(not result.get("isError"), data, _hide(summary), secret)
