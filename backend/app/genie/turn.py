"""Runs one checked turn and streams it to the browser as server-sent events.

Events: start, text (as it is written), tool_call, tool_result, cart_updated (reload GET /api/cart),
then done ({"message": the saved reply, "pending": what the next message may say yes to}) or error
(a friendly message in the usual error format).

A turn is either the user's answer to a pending question, run by code with fixed replies and no model
(genie/actions.py), or a normal turn with the model (genie/loop.py).
The turn's internal key is made first and deleted at the end, whatever happens.
"""
import json
import logging
import time
from collections.abc import AsyncIterator

import anyio
import anyio.to_thread

from app.core.errors import error_body
from app.genie import actions, prompt
from app.genie.llm import LLMUnavailable
from app.genie.loop import Rules, Turn, run_turn
from app.genie.mcp_client import McpToolClient, ToolsUnavailable
from app.guardrails.replies import Instructions
from app.mcp_server.db import session
from app.services import catalogue, chat, tokens

log = logging.getLogger("twiggy.genie")
INSTRUCTIONS = Instructions(prompt.private_text(), prompt.DATA_MARKERS)  # never repeated to the user


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


async def run_in_db(app, work):
    """Runs work(db) in its own transaction, in a worker thread."""
    def run():
        with session(app) as db:
            return work(db)
    return await anyio.to_thread.run_sync(run)


async def _events(app, llm, tools: McpToolClient, start: chat.TurnStart, message: str, turn: Turn):
    if start.action:
        async for e in actions.run_action(start.action, start.pending, tools, turn):
            yield e
        return
    specs = await tools.function_specs()
    messages = [prompt.system_message(start.profile, start.cart, start.note),
                *start.history, {"role": "user", "content": message}]

    async def dish_name(dish_id: str):
        return await run_in_db(app, lambda db: catalogue.dish_name(db, dish_id))
    rules = Rules(asked_words=start.asked_words, stated_amounts=start.stated_amounts,
                  cart_dishes={i["dish_id"] for i in start.cart["items"]}, dish_name=dish_name)
    async for e in run_turn(llm, tools, specs, messages, turn, rules):
        yield e


async def stream_turn(app, base_url: str, llm, start: chat.TurnStart, message: str) -> AsyncIterator[str]:
    started = time.perf_counter()
    yield sse("start", {"conversation_id": str(start.conversation_id)})
    turn, key, tools, failure = Turn(), None, None, None
    try:
        key = await run_in_db(app, lambda db: tokens.create_internal(db, start.user_id))
        tools = McpToolClient(app, base_url, key["token"])
        async for event, data in _events(app, llm, tools, start, message, turn):
            yield sse(event, data)
    except LLMUnavailable as e:
        failure = e
        log.warning("Genie turn failed: %s %s", type(e).__name__, getattr(e, "reason", e))
    except ToolsUnavailable as e:
        failure = e
        log.error("Genie turn failed: tools unavailable (%s)", e)
    except Exception as e:  # never show details; the log gets only the error type
        failure = e
        log.error("Genie turn crashed: %s", type(e).__name__)
    finally:
        with anyio.CancelScope(shield=True):
            if tools is not None:
                await tools.aclose()
            if key is not None:
                try:
                    await run_in_db(app, lambda db: tokens.delete_internal(db, key["id"]))
                except Exception as e:  # it expires by itself in a few minutes anyway
                    log.warning("Couldn't delete Genie's key: %s", type(e).__name__)

    latency = int((time.perf_counter() - started) * 1000)
    if failure is None:
        try:
            saved = await run_in_db(app, lambda db: chat.save_turn(db, start, message, turn.text, turn.tools,
                                                             turn.llm_calls, latency, turn.cards, turn.pending,
                                                             None if start.action else turn.seen_dishes,
                                                             None if start.action else INSTRUCTIONS))
        except Exception as e:
            log.error("Saving a Genie turn failed: %s", type(e).__name__)
            yield sse("error", {**_body(chat.FAILED), "saved": None, "pending": None})
            return
        yield sse("done", saved)
        return
    saved = None
    if turn.tools:  # tools ran, so the cart may have changed: keep an honest record, never half an answer
        try:
            saved = await run_in_db(app, lambda db: chat.save_turn(
                db, start, message, chat.failed_reply(turn.tools), turn.tools, turn.llm_calls, latency,
                turn.cards, turn.pending))
        except Exception as e:
            log.error("Saving a failed Genie turn failed: %s", type(e).__name__)
    # The model being unavailable (quota, overload, timeout) is told apart from a fault in Genie itself.
    error = chat.UNAVAILABLE if isinstance(failure, LLMUnavailable) else chat.FAILED
    yield sse("error", {**_body(error), "saved": saved["message"] if saved else None,
                        "pending": saved["pending"] if saved else None})


def _body(e) -> dict:
    return error_body(e.code, e.message, e.next_step)
