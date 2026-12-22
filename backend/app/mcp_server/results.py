"""Every tool answer is a normal tool result with structured data and a short plain-text summary.

A refused action (allergen, diet, closed, bad confirmation id, ...) is a result marked isError with
{"error": {"code", "message", "next_step"}}, so the assistant can read it and tell the user.
Protocol errors are kept for broken input and a missing token.
"""
from mcp_types import CallToolResult, TextContent

from app.core.errors import AppError, error_body


def ok(data: dict, summary: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(text=summary)], structured_content=data)


def refused(e: AppError) -> CallToolResult:
    return CallToolResult(content=[TextContent(text=f"Refused ({e.code}): {e.message} Next step: {e.next_step}")],
                          structured_content=error_body(e.code, e.message, e.next_step), is_error=True)


def internal_error() -> CallToolResult:
    return refused(AppError("INTERNAL_ERROR", "Something went wrong on our side.", "Try again in a moment."))
