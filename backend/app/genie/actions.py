"""Turns handled by code alone, without the model: the user's answer to the question Genie was waiting on.

- place:    a clear yes (or Confirm on the current preview card) -> place_order with the saved id.
            Above ₹2,000 the first try returns RECONFIRMATION_REQUIRED: a new preview asks once more.
            If the cart changed, or the preview expired or was used, nothing is placed: a new preview is shown.
- outdated: Confirm on a card that isn't the current preview -> nothing is placed; a new preview is shown.
- cancel / replace: a clear yes -> cancel_order / add_to_cart with replace_cart, as asked.
- declined: a clear no (or the No button) -> nothing happens.
- stale_question: Yes / No on a question that is no longer open -> nothing happens, and the reply says so.
- held:     a message the mic sent by itself while a question was open -> nothing happens; the question
            stays open and the reply says how to answer it.
- reorder:  an "Order again" chip -> add_to_cart of that dish (one).
- repeat_last: "same as last time" -> the latest order that wasn't cancelled. If every dish can be ordered,
            they are added and the bill is shown (today's prices); otherwise nothing is added, the reply says
            which dishes can't be ordered and why, and asks before adding the rest.
- repeat:   a clear yes to "add the rest" -> those dishes are added and the bill is shown.
A cart from another restaurant is never replaced without a yes.

Replies are fixed sentences built from the tools' structured results. All calls go through /mcp, and each
step is streamed as it happens. Confirmation ids never appear in the trace, the reply or the events.
"""
import time
from collections.abc import AsyncIterator

from app.genie.loop import Turn, trace_entry
from app.genie.mcp_client import McpToolClient, ToolOutcome

STALE_REASONS = {
    "CONFIRMATION_STALE": "Your cart, address, spending limit or notes changed after that preview, so I didn't place it.",
    "CONFIRMATION_EXPIRED": "That preview is more than 10 minutes old, so I didn't place it.",
    "CONFIRMATION_USED": "That preview was already used, so I didn't place anything new.",
    "CONFIRMATION_NOT_FOUND": "That preview is out of date, so I didn't place it.",
}
OUTDATED = "That preview is out of date, so I didn't place it."
STALE_QUESTION = "That question is no longer open, so I didn't change anything. Tell me what you'd like."
HELD = {  # a message the mic sent by itself while a question was open: it answers nothing
    "order": "I heard you, but I didn't place anything. To order, tap Confirm on the bill, or type yes and press Send.",
    "other": "I heard you, but I didn't change anything. Tap Yes or No under my question, or type your answer "
             "and press Send.",
}
DECLINED = {
    "order": "Okay, I won't place it. Your cart is still here whenever you're ready.",
    "cancel": "Okay, I won't cancel it. Your order carries on as before.",
    "replace_cart": "Okay, I'll keep your current cart as it is.",
    "add": "Okay, I won't add it. Tell me what you'd like instead.",
    "repeat": "Okay, I won't add anything. Tell me what you'd like instead.",
}

Events = AsyncIterator[tuple[str, dict]]


class _Steps:
    """Runs tools by code and records them in the trace, the way the browser shows tool steps."""

    def __init__(self, tools: McpToolClient, turn: Turn):
        self.tools, self.turn, self.n = tools, turn, 0
        self.last: ToolOutcome | None = None

    async def run(self, name: str, arguments: dict, shown_arguments: dict, done_label: str) -> Events:
        """Yields the step's events; the outcome is left in self.last."""
        self.n += 1
        call_id = f"code_{self.n}"
        yield "tool_call", {"id": call_id, "name": name, "arguments": shown_arguments}
        started = time.perf_counter()
        outcome = await self.tools.run(name, arguments)
        summary = done_label if outcome.ok else f"Not done: {outcome.message}"
        entry = trace_entry(call_id, name, shown_arguments, outcome, int((time.perf_counter() - started) * 1000),
                            summary=summary, by="code")
        self.turn.tools.append(entry)
        self.last = outcome
        yield "tool_result", entry
        if name in ("add_to_cart", "place_order", "cancel_order"):
            yield "cart_updated", {}

    def say(self, text: str) -> tuple[str, dict]:
        self.turn.texts.append(text)
        return "text", {"delta": text}


async def _new_preview(steps: _Steps, lead: str, max_total: int | None = None) -> Events:
    args = {"max_total": max_total} if max_total else {}
    async for e in steps.run("preview_order", args, args, "Prepared a new bill"):
        yield e
    preview = steps.last
    if preview.ok and preview.secret:
        steps.turn.pending = {"kind": "order", "confirmation_id": preview.secret, "total": preview.data["total"],
                              "level": preview.data["level"]}
        steps.turn.cards["preview"] = preview.data
        yield steps.say(f"{lead} Here's the current bill (₹{preview.data['total']}): confirm if it looks right."
                        .strip())
    else:
        yield steps.say(f"{lead} {preview.message}".strip())


def _added(tool: dict) -> bool:
    args = tool.get("arguments") if isinstance(tool.get("arguments"), dict) else {}
    return tool.get("name") == "add_to_cart" and bool(tool.get("ok")) and args.get("quantity") != 0


def needs_bill(turn: Turn) -> bool:
    """After a model turn on an order ("order X", "get me X"): a dish was added, no bill was made, and
    Genie isn't waiting on a question (another restaurant's cart, a swap) or asking one ([ASK])."""
    return (turn.pending is None and any(_added(t) for t in turn.tools)
            and not any(t.get("name") == "preview_order" for t in turn.tools) and "[ASK]" not in turn.text)


async def bill_after_add(tools: McpToolClient, turn: Turn, max_total: int | None = None) -> Events:
    """Shows the bill in the same reply as the add, when the model didn't. Nothing is placed: the bill
    becomes the pending order that only the user's yes places. max_total is a limit the user wrote in this
    message ("under 300"), so a total above it is refused just as when the model passes it."""
    steps = _Steps(tools, turn)
    steps.n = 100  # its own call ids, apart from any code step earlier in the turn
    texts_before = len(turn.texts)
    async for e in _new_preview(steps, "", max_total):
        if e[0] == "text" and texts_before:
            e = ("text", {"delta": "\n\n" + e[1]["delta"]})  # a new paragraph after Genie's own words
        yield e


async def _place(steps: _Steps, pending: dict) -> Events:
    async for e in steps.run("place_order", {"confirmation_id": pending["confirmation_id"]}, {},
                             "Placed after your confirmation"):
        yield e
    placed = steps.last
    if placed.ok:
        o = placed.data
        steps.turn.cards["order"] = o
        yield steps.say(f"Done! Your order from {o['restaurant']['name']} is placed: ₹{o['total']}, arriving in "
                        f"about {o['minutes_left']} min. You can follow it below.")
    elif placed.code == "RECONFIRMATION_REQUIRED":
        lead = f"This order is ₹{pending['total']}, above ₹2,000, so please confirm once more."
        async for e in _new_preview(steps, lead):
            yield e
    elif placed.code in STALE_REASONS:
        async for e in _new_preview(steps, STALE_REASONS[placed.code]):
            yield e
    else:
        yield steps.say(f"I didn't place the order: {placed.message}")


async def _cancel(steps: _Steps, pending: dict) -> Events:
    order_id = pending["order_id"]
    async for e in steps.run("cancel_order", {"order_id": order_id}, {"order_id": order_id},
                             "Cancelled after your confirmation"):
        yield e
    out = steps.last
    if out.ok:
        steps.turn.cards["order"] = out.data
        yield steps.say(f"Your order from {out.data['restaurant']['name']} is cancelled.")
    else:
        yield steps.say(f"I couldn't cancel it: {out.message}")


async def _replace(steps: _Steps, pending: dict, replace_cart: bool = True) -> Events:
    """After a yes: start a new cart with the dish (replace_cart), or add the alternative that was offered."""
    args = {"dish_id": pending["dish_id"], "quantity": pending["quantity"], "mode": pending["mode"],
            "replace_cart": replace_cart, "exclude_allergens": pending["exclude_allergens"]}
    shown = {k: v for k, v in args.items() if v not in (None, [])}
    label = "Replaced your cart after your confirmation" if replace_cart else "Added after your confirmation"
    async for e in steps.run("add_to_cart", args, shown, label):
        yield e
    out = steps.last
    if out.ok:
        item = next((i for i in out.data["items"] if i["dish_id"] == pending["dish_id"]), None)
        what = f"{item['quantity']} x {item['name']}" if item else "your dish"
        start = "I started a new cart" if replace_cart else "I added it to your cart"
        yield steps.say(f"Done: {start} from {out.data['restaurant']['name']} with {what}. "
                        f"Total ₹{out.data['total']}. Say \"order it\" when you're ready.")
    elif out.code == "RESTAURANT_CONFLICT":
        steps.turn.pending = {**pending, "kind": "replace_cart"}
        yield steps.say("Your cart has dishes from another restaurant. Should I empty it and start a new cart "
                        "with this dish?")
    else:
        yield steps.say(f"I couldn't change the cart: {out.message} Your cart is unchanged.")


def _price_notes(items: list[dict], cart_items: list[dict]) -> str:
    """ "Masala Dosa is ₹120 now (₹110 last time)." for each dish whose price changed. Bills always use
    today's prices; this only says so."""
    now = {i["dish_id"]: i["price"] for i in cart_items}
    changed = [f"{i['name']} is ₹{now[i['dish_id']]} now (₹{i['paid']} last time)"
               for i in items if i.get("paid") is not None and i["dish_id"] in now and now[i["dish_id"]] != i["paid"]]
    return (" " + "; ".join(changed) + ".") if changed else ""


def _list(items: list[dict]) -> str:
    return ", ".join(f"{i['quantity']} x {i['name']}" for i in items)


async def _reorder(steps: _Steps, pending: dict) -> Events:
    """An "Order again" chip: add that dish (one), like any add. Another restaurant's cart still asks first."""
    args = {"dish_id": pending["dish_id"], "quantity": 1, "mode": "add", "replace_cart": False}
    async for e in steps.run("add_to_cart", args, {"dish_id": pending["dish_id"], "quantity": 1},
                             "Added from your past orders"):
        yield e
    out = steps.last
    if out.ok:  # a chip is an order: show the bill in the same reply
        item = next(i for i in out.data["items"] if i["dish_id"] == pending["dish_id"])
        note = _price_notes([pending], out.data["items"])
        async for e in _new_preview(steps, f"Added {item['name']} from {out.data['restaurant']['name']} to your "
                                           f"cart.{note}"):
            yield e
    elif out.code == "RESTAURANT_CONFLICT":
        steps.turn.pending = {"kind": "replace_cart", "dish_id": pending["dish_id"], "quantity": 1, "mode": "add",
                              "exclude_allergens": [], "name": pending.get("name")}
        yield steps.say("Your cart has dishes from another restaurant. Should I empty it and start a new cart "
                        "with this dish?")
    else:
        yield steps.say(f"I couldn't add it: {out.message} Your cart is unchanged.")


async def _add_items(steps: _Steps, pending: dict, replace_cart: bool) -> Events:
    """Adds every dish of an order to repeat (quantities as ordered), then shows the bill at today's prices.
    Another restaurant's cart: nothing is added, and the user is asked whether to replace it. If a dish
    fails midway, the reply says exactly what was and wasn't added."""
    items, where = pending["items"], pending["restaurant"]["name"]
    label = "Replaced your cart after your confirmation" if replace_cart else "Added from your last order"
    added = []
    for n, it in enumerate(items):
        args = {"dish_id": it["dish_id"], "quantity": it["quantity"], "mode": "set",
                "replace_cart": replace_cart and n == 0}
        async for e in steps.run("add_to_cart", args, {k: v for k, v in args.items() if v is not False}, label):
            yield e
        out = steps.last
        if out.ok:
            added.append(it)
            continue
        if out.code == "RESTAURANT_CONFLICT" and not added:
            steps.turn.pending = {**pending, "kind": "replace_cart"}
            yield steps.say(f"Your cart has dishes from another restaurant. Should I empty it and start a new "
                            f"cart with your last order from {where}?")
            return
        did = f" I added {_list(added)}." if added else " Nothing was added."
        yield steps.say(f"I couldn't add {it['name']}: {out.message}{did} Tell me how you'd like to go on.")
        return
    lead = f"Added your last order from {where}: {_list(added)}.{_price_notes(added, steps.last.data['items'])}"
    async for e in _new_preview(steps, lead):
        yield e


async def _repeat_last(steps: _Steps, pending: dict) -> Events:
    """ "Same as last time": the latest order that wasn't cancelled. All dishes orderable: add them and show
    the bill. Some not: add nothing, say which and why, and ask before adding the rest."""
    plan = pending.get("plan")
    if not plan:
        yield steps.say("[ASK] You don't have a past order to repeat yet. What would you like to eat?")
        return
    ok = [i for i in plan["items"] if i["ok"]]
    blocked = [i for i in plan["items"] if not i["ok"]]
    where = plan["restaurant"]["name"]
    if not blocked:
        async for e in _add_items(steps, {"items": ok, "restaurant": plan["restaurant"]}, replace_cart=False):
            yield e
        return
    why = "; ".join(f"{i['name']} ({i['reason']})" for i in blocked)
    if not ok:
        yield steps.say(f"[ASK] None of the dishes from your last order at {where} can be ordered now: {why}. "
                        "What would you like instead?")
        return
    steps.turn.pending = {"kind": "repeat", "items": ok, "restaurant": plan["restaurant"]}
    yield steps.say(f"From your last order at {where}, these can't be ordered now: {why}. "
                    f"Should I add the rest: {_list(ok)}?")


async def run_action(action: str, pending: dict | None, tools: McpToolClient, turn: Turn) -> Events:
    steps = _Steps(tools, turn)
    if action == "declined":
        yield steps.say(DECLINED[pending["kind"]])
        return
    if action == "stale_question":
        yield steps.say(STALE_QUESTION)
        return
    if action == "held":
        yield steps.say(HELD["order" if pending["kind"] == "order" else "other"])
        return
    several = bool(pending and pending.get("items"))
    flow = {"place": lambda: _place(steps, pending), "outdated": lambda: _new_preview(steps, OUTDATED),
            "cancel": lambda: _cancel(steps, pending),
            "replace": lambda: _add_items(steps, pending, True) if several else _replace(steps, pending),
            "add": lambda: _replace(steps, pending, replace_cart=False),
            "reorder": lambda: _reorder(steps, pending),
            "repeat_last": lambda: _repeat_last(steps, pending),
            "repeat": lambda: _add_items(steps, pending, False)}[action]
    async for e in flow():
        yield e
