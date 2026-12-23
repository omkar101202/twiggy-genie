"""One chat turn with the model: ask it, run the tools it calls through /mcp, give it the results, repeat.

At most MAX_STEPS model calls per turn. Yields events for the browser as they happen, and fills in `turn`.

What the model can't do by itself (services/consent.py decides what counts as a yes):
- place an order: it has no place_order tool. A successful preview becomes the turn's pending order,
  which only the user's clear yes in the next message can place (genie/actions.py).
- cancel an order: cancel_order only checks the order and records a pending cancel; the model must ask.
- replace the cart: add_to_cart always runs with replace_cart false. If the cart holds another
  restaurant, the dish becomes a pending replace and the model must ask.
- swap in another dish: if the user's message names a dish, add_to_cart of a dish that doesn't match it
  isn't run; it becomes a pending alternative and the model must ask (guardrails/requests.py).
- set a spending limit: a max_total the user never wrote in this conversation is ignored.
- make up a dish: `seen_dishes` records the dish ids the tools returned, and services/chat.py replaces a
  reply that names any other dish.
"""
import json
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

from app.genie import prompt
from app.guardrails.requests import dish_matches
from app.genie.llm import Completion, TextDelta
from app.genie.mcp_client import CART_TOOLS, McpToolClient, ToolOutcome, refused

DISH_ID = re.compile(r"D\d{4}")
MAX_STEPS = 8
TRACE_SUMMARY_CHARS = 300
TOO_MANY_STEPS = "I stopped there because that took too many steps. Tell me what you'd like next."
NO_ANSWER = "Sorry, I didn't get an answer this time. Please try again."
PREVIEW_NOTE = ("The bill is shown to the user as a card with a Confirm button. Ask them to check it and confirm. "
                "You can't place the order: the app places it only after their clear yes. Never say it is placed.")


@dataclass
class Turn:
    texts: list[str] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)  # the trace
    llm_calls: list[dict] = field(default_factory=list)  # model, tokens and time of each model call
    cards: dict = field(default_factory=dict)  # "preview" and/or "order", from tool data
    pending: dict | None = None  # what the next message may say yes to
    seen_dishes: set[str] = field(default_factory=set)  # dish ids the tools returned in this turn

    @property
    def text(self) -> str:
        return "\n\n".join(t for t in self.texts if t.strip()).strip()


async def _no_name(_dish_id: str) -> str | None:
    return None


@dataclass
class Rules:
    """What the user's own words allow in this turn (services/chat.py works them out)."""
    asked_words: list[str] = field(default_factory=list)  # the dish the message names; [] = any dish
    stated_amounts: set[int] = field(default_factory=set)  # numbers the user wrote in this conversation
    cart_dishes: set[str] = field(default_factory=set)  # dishes in the cart (editing them is always fine)
    dish_name: Callable[[str], Awaitable[str | None]] = _no_name  # a dish's name, from the database


def dish_ids_returned(data) -> set[str]:
    """Every dish id in a tool's structured result (search, menu, cart, bill, order)."""
    found, stack = set(), [data]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ("id", "dish_id") and isinstance(v, str) and DISH_ID.fullmatch(v):
                    found.add(v)
                else:
                    stack.append(v)
        elif isinstance(value, list):
            stack.extend(value)
    return found


def parse_arguments(raw: str):
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else raw
    except ValueError:
        return raw


def trace_entry(call_id: str, name: str, arguments, outcome: ToolOutcome, ms: int, summary: str | None = None,
                by: str = "genie") -> dict:
    return {"id": call_id, "name": name, "arguments": arguments, "ok": outcome.ok, "code": outcome.code,
            "summary": (summary or outcome.summary)[:TRACE_SUMMARY_CHARS], "ms": ms, "by": by}


def _wanted(args: dict, kind: str, name: str | None) -> dict:
    """The dish a question asks about. Its name lets the user's yes mention it ("ye thali order kar do")."""
    return {"kind": kind, "dish_id": args.get("dish_id"), "quantity": args.get("quantity", 1),
            "mode": args.get("mode", "add"), "exclude_allergens": args.get("exclude_allergens") or [],
            "name": name}


async def _add_to_cart(tools: McpToolClient, args: dict, turn: Turn, rules: Rules) -> ToolOutcome:
    args = {**args, "replace_cart": False}  # only code replaces a cart, after the user's yes
    dish_id = args.get("dish_id")
    if (rules.asked_words and isinstance(dish_id, str) and args.get("quantity", 1) != 0
            and dish_id not in rules.cart_dishes):
        name = await rules.dish_name(dish_id)
        if name and not dish_matches(name, rules.asked_words):
            asked = " ".join(rules.asked_words)
            turn.pending = _wanted(args, "add", name)
            turn.seen_dishes.add(dish_id)  # a real dish, which the model may offer
            return refused("ASK_BEFORE_SWAPPING", f"{name} is not the {asked} the user asked for, so it wasn't added.",
                           f"Tell the user you found no {asked} for them, offer {name} as one alternative and ask "
                           "whether to add it. If they agree, the app adds it. Don't add another dish yourself.")
    outcome = await tools.run("add_to_cart", args)
    if outcome.code == "RESTAURANT_CONFLICT":
        name = await rules.dish_name(dish_id) if isinstance(dish_id, str) else None
        turn.pending = _wanted(args, "replace_cart", name)
        outcome.data["error"]["next_step"] = ("Ask the user whether to empty their cart and start a new one with "
                                              "this dish. If they say yes, the app does it.")
    elif outcome.ok:
        rules.cart_dishes = {i["dish_id"] for i in outcome.data.get("items", [])}
        if turn.pending and turn.pending["kind"] == "order":
            turn.pending = None  # the cart changed after the preview, so that preview no longer counts
            turn.cards.pop("preview", None)
    return outcome


async def _preview_order(tools: McpToolClient, raw_arguments: str, rules: Rules) -> ToolOutcome:
    """A max_total the user never wrote is not their limit: it is dropped, and the model is told."""
    args = parse_arguments(raw_arguments)
    limit = args.get("max_total") if isinstance(args, dict) else None
    if isinstance(limit, int) and not isinstance(limit, bool) and limit not in rules.stated_amounts:
        args = {k: v for k, v in args.items() if k != "max_total"}
        outcome = await tools.run("preview_order", args)
        note = f"max_total {limit} was ignored: the user didn't state that limit."
        outcome.summary = f"{note} {outcome.summary}"
        outcome.data = {**outcome.data, "ignored": note}
        return outcome
    return await tools.call("preview_order", raw_arguments)


async def _cancel_order(tools: McpToolClient, args: dict, turn: Turn) -> ToolOutcome:
    """Never cancels: checks the order and records a pending cancel that the user's yes confirms."""
    if not isinstance(args.get("order_id"), str):
        return await tools.run("cancel_order", args)  # let /mcp report the bad argument
    track = await tools.run("track_order", {"order_id": args["order_id"]})
    if not track.ok:
        return track
    order = track.data
    turn.cards["order"] = order
    if not order.get("can_cancel"):
        return refused("CANCEL_NOT_ALLOWED", f"This order is {order['status']} and can no longer be cancelled.",
                       "Tell the user. Only PLACED or ACCEPTED orders can be cancelled.")
    turn.pending = {"kind": "cancel", "order_id": order["id"]}
    return refused("ASK_USER_FIRST", f"Ask the user to confirm cancelling the order from "
                                     f"{order['restaurant']['name']} (₹{order['total']}).",
                   "Their clear yes in the next message cancels it. You can't cancel it yourself.")


async def run_tool(tools: McpToolClient, name: str, raw_arguments: str, turn: Turn,
                   rules: Rules | None = None) -> ToolOutcome:
    rules = rules or Rules()
    args = parse_arguments(raw_arguments)
    if name == "add_to_cart" and isinstance(args, dict):
        return await _add_to_cart(tools, args, turn, rules)
    if name == "cancel_order" and isinstance(args, dict) and name in tools.allowed:
        return await _cancel_order(tools, args, turn)
    if name == "preview_order" and name in tools.allowed:
        outcome = await _preview_order(tools, raw_arguments, rules)
    else:
        outcome = await tools.call(name, raw_arguments)
    if name == "preview_order" and outcome.ok and outcome.secret:
        turn.pending = {"kind": "order", "confirmation_id": outcome.secret, "total": outcome.data.get("total"),
                        "level": outcome.data.get("level")}
        turn.cards["preview"] = outcome.data
    elif name == "track_order" and outcome.ok:
        turn.cards["order"] = outcome.data
    return outcome


async def run_turn(llm, tools: McpToolClient, specs: list[dict], messages: list[dict], turn: Turn,
                   rules: Rules | None = None) -> AsyncIterator[tuple[str, dict]]:
    rules = rules or Rules()
    for step in range(MAX_STEPS):
        last = step == MAX_STEPS - 1
        step_text, completion = [], None
        async for item in llm.stream(messages, specs, tool_choice="none" if last else None):
            if isinstance(item, TextDelta):
                if not step_text and turn.text:
                    yield "text", {"delta": "\n\n"}
                step_text.append(item.text)
                yield "text", {"delta": item.text}
            elif isinstance(item, Completion):
                completion = item
        if completion is None:
            break
        turn.texts.append("".join(step_text))
        turn.llm_calls.append({"model": completion.model, "input_tokens": completion.input_tokens,
                               "output_tokens": completion.output_tokens, "ms": completion.ms})
        if not completion.tool_calls:
            break
        if last:  # the model ignored tool_choice "none": don't run anything more
            turn.texts.append(TOO_MANY_STEPS)
            yield "text", {"delta": "\n\n" + TOO_MANY_STEPS}
            break
        messages.append({"role": "assistant", "content": completion.text or None,
                         "tool_calls": [c.as_message_part() for c in completion.tool_calls]})
        for call in completion.tool_calls:
            arguments = parse_arguments(call.arguments)
            yield "tool_call", {"id": call.id, "name": call.name, "arguments": arguments}
            started = time.perf_counter()
            outcome = await run_tool(tools, call.name, call.arguments, turn, rules)
            entry = trace_entry(call.id, call.name, arguments, outcome, int((time.perf_counter() - started) * 1000))
            turn.tools.append(entry)
            turn.seen_dishes |= dish_ids_returned(outcome.data)
            yield "tool_result", entry
            if call.name in CART_TOOLS:
                yield "cart_updated", {}
            data = {**outcome.data, "note": PREVIEW_NOTE} if call.name == "preview_order" and outcome.ok \
                else outcome.data
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": prompt.tool_result_text(data)})
    if not turn.text:
        turn.texts.append(NO_ANSWER)
        yield "text", {"delta": NO_ANSWER}
