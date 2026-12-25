"""Chat rules: who may send what, how much history the model sees, what Genie may act on, and what is saved.

- A message is 1 to MAX_MESSAGE_CHARS characters. At most CHAT_RATE_PER_MINUTE messages a minute per user.
- All users together may spend LLM_DAILY_SPEND_CAP_USD a day (India time), counted from the cost saved
  on messages. Once reached, Genie rests until tomorrow; the rest of the site keeps working.
- The model sees the last HISTORY_MESSAGES messages of the conversation, the current one included.
- What the user's own words allow (guardrails/requests.py): if their message names a dish, Genie may add
  only a dish that matches it; anything else is offered and added after their yes. A max_total counts only
  if the user wrote that number in this conversation.
- The yes gate: a conversation has at most one pending question (an order preview, a cancel, replacing
  the cart, or adding an alternative), saved with the reply that asked it. Only the user's very next message answers it, so it is
  cleared as soon as that message arrives. A clear yes (services/consent.py) runs it, a clear no drops it,
  and anything else goes to the model, which can't place, cancel or replace by itself. Confirm on a
  preview card counts only for the current pending preview of the user's own conversation. The Yes / No
  buttons under a question (cancel, replace the cart, add an alternative, add the rest of the last order)
  count only for the question that is still open; an older one does nothing. A yes to a question may also
  name what it asks about ("ye thali order kar do"). When Genie has to ask the same thing again, its reply
  says how to answer.
- A message the mic sent by itself (voice_auto) never answers a pending question: nothing is placed,
  cancelled, replaced or added, the question stays open on its own reply, and Genie says how to answer.
- Allergens the user says to avoid in a typed message ("doodh se allergy hai", "no peanuts") are added to
  the cart's chat allergens by code, whatever the model does (guardrails/requests.stated_allergens).
- A turn is saved only when it finished: the user's message and Genie's reply, together, with the tool
  trace, cards, the model that answered, tokens, time and cost at that model's list price. If the model
  failed before any tool ran, nothing is saved. If it failed after tools ran (the cart may have changed),
  the reply saved says what was done, built from the trace, never half an answer.
- Each user sees only their own conversations. "New conversation" starts an empty one.
- Genie writes a dish's id in brackets after its name ("Masala Dosa [D2101]"). The reply's dish cards are
  built from those ids out of the database, checked for this user like a menu, never from the model's text.
  Preview and order cards come from the tools' structured results. Confirmation ids are never shown.
- Genie names only dishes the data gave it: a reply with a dish id no tool returned (and not in the cart or
  the conversation) loses the sentences naming it before it is saved or shown; if nothing honest is left,
  or the rest still asks something, it becomes a "couldn't find it" question.
- Genie never repeats its instructions: a reply copying them loses those sentences (guardrails/replies.py).
- Each reply carries `spoken`, the only text the browser reads aloud (services/speech.py): no ids, ₹ as
  rupees, and for a bill its total, delivery time and how to confirm.
"""
import logging
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as Db

from app.core import rate_limit
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import Conversation, Message
from app.guardrails import requests as request_rules
from app.guardrails.replies import Instructions, sentences
from app.services import cart as carts
from app.services import catalogue, consent, profiles, speech, steps, suggestions

MAX_MESSAGE_CHARS = 1000
MAX_CARDS = 6
log = logging.getLogger(__name__)
DISH_ID_IN_TEXT = re.compile(r"\[(D\d{4})\]")
ASK_MARKER = re.compile(r"\s*\[ASK\]\s*")  # Genie starts a clarifying question with it (genie/prompt.py)
HISTORY_MESSAGES = 20
SHOWN_MESSAGES = 100  # GET /api/chat returns at most this many, the latest
CONFIRM_TEXT = "Confirm"  # saved as the user's message when the Confirm button is used
ANSWER_TEXT = {"yes": "Yes", "no": "No"}  # saved as the user's message for the Yes / No buttons
ACTIONS = {"order": "place", "cancel": "cancel", "replace_cart": "replace", "add": "add", "repeat": "repeat"}
BUTTON_KINDS = ("cancel", "replace_cart", "add", "repeat")  # questions shown with Yes / No buttons
ASK_AGAIN = {"order": "Tap Confirm on the bill, or reply yes / haan.", **{k: "Tap Yes, or reply yes / haan."
                                                                          for k in BUTTON_KINDS}}
# The model didn't answer (quota, overload, timeout): nothing wrong with Genie itself.
UNAVAILABLE = AppError("GENIE_UNAVAILABLE", "Genie can't answer right now.",
                       "Try again in a minute. You can still order from the Restaurants and Cart pages.", status=503)
# Anything else went wrong in the turn: a Genie fault. Never shows details.
FAILED = AppError("GENIE_FAILED", "Genie ran into a problem with that message.",
                  "Try again, or order from the Restaurants and Cart pages.", status=500)
DONE_PHRASES = {"add_to_cart": "updated your cart", "preview_order": "prepared your bill",
                "search_restaurants": "searched for dishes", "get_menu": "looked at a menu",
                "view_cart": "checked your cart", "track_order": "checked your order"}

# The model's notes for the turn, when the user's message relates to a pending question.
NOTES = {
    "yes_without_pending": ("The user's message looks like a yes, but nothing is waiting for their confirmation, so "
                            "no order can be placed now. If they want to order, call preview_order and ask them to "
                            "confirm the bill. If they were answering another question of yours, act on that."),
    "order_not_a_yes": ("An order preview was waiting, but this message isn't a clear yes, so nothing was placed and "
                        "that preview no longer counts. If they asked for a change, make it and preview again."),
    "cancel_not_a_yes": ("You asked whether to cancel an order, but this message isn't a clear yes, so nothing was "
                         "cancelled. Ask again if they still want to cancel."),
    "replace_cart_not_a_yes": ("You asked whether to replace the cart, but this message isn't a clear yes, so the "
                               "cart is unchanged."),
    "add_not_a_yes": ("You offered an alternative dish, but this message isn't a clear yes, so it wasn't added. "
                      "If they agreed in other words, add it now."),
    "repeat_not_a_yes": ("The app asked whether to add the rest of the user's last order, but this message isn't a "
                         "clear yes, so nothing was added. Ask again if needed; never add only part of it silently."),
    "order_request": ("This message is an order. After add_to_cart succeeds, call preview_order in this same turn so "
                      "the bill card shows, then ask the user to check it and say yes. If you need to ask something "
                      "first, or the dish was refused, don't call preview_order."),
}


@dataclass
class TurnStart:
    conversation_id: UUID
    user_id: UUID
    history: list[dict]  # earlier messages for the model, oldest first
    profile: dict
    cart: dict
    action: str | None = None  # place / outdated / cancel / replace / declined: handled by code, no model
    pending: dict | None = None  # the question this message answers, if any
    note: str | None = None  # for the model, when the message relates to a pending question
    asked_words: list[str] = field(default_factory=list)  # the dish this message names, if any
    stated_amounts: set[int] = field(default_factory=set)  # numbers the user wrote in this conversation
    message: str = ""  # the user's message as saved and shown (a chip's text is written here, not sent)
    past_orders: str = "none"  # the last orders that weren't cancelled, as data for the model
    past_dishes: set[str] = field(default_factory=set)  # their dish ids, which Genie may name
    asked_before: str | None = None  # the kind of question this message didn't clearly answer
    keep_pending: dict | None = None  # the question stays open as it was (a message the mic sent by itself)
    order_request: bool = False  # the user's words are an order (guardrails/requests.asks_to_order): an add
    # in this reply is followed by the bill, run by code if the model didn't (genie/actions.bill_after_add)
    order_limit: int | None = None  # a limit the user wrote in that order ("under 300"): that bill's max_total


def check_message(message) -> str:
    if not isinstance(message, str) or not message.strip():
        raise AppError("EMPTY_MESSAGE", "The message is empty.", "Type what you'd like to eat.", status=422)
    message = message.strip()
    if len(message) > MAX_MESSAGE_CHARS:
        raise AppError("MESSAGE_TOO_LONG", f"Messages can have at most {MAX_MESSAGE_CHARS} characters.",
                       "Send a shorter message.", status=422)
    return message


def price_for(model: str) -> tuple[Decimal, Decimal]:
    """USD per million tokens (input, output) for the model that answered."""
    s = get_settings()
    if model and model == s.llm_fallback_model and model != s.llm_model:
        return Decimal(str(s.llm_fallback_price_input_per_mtok)), Decimal(str(s.llm_fallback_price_output_per_mtok))
    return Decimal(str(s.llm_price_input_per_mtok)), Decimal(str(s.llm_price_output_per_mtok))


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal:
    price_in, price_out = price_for(model)
    cost = (price_in * input_tokens + price_out * output_tokens) / Decimal(1_000_000)
    return cost.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def spent_today(db: Db) -> Decimal:
    return db.execute(text(
        "SELECT coalesce(sum(cost_usd), 0) FROM messages WHERE created_at >= "
        "(date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')")).scalar_one()


def _limit(db: Db, user_id: UUID) -> None:
    try:
        rate_limit.hit(db, f"chat:{user_id}", get_settings().chat_rate_per_minute)
    except AppError as e:
        raise AppError("RATE_LIMITED", "You're sending messages too quickly.", "Wait a minute, then send again.",
                       status=429) from e
    if spent_today(db) >= Decimal(str(get_settings().llm_daily_spend_cap_usd)):
        raise AppError("SPEND_CAP_REACHED", "Genie has reached today's usage limit.",
                       "Try again tomorrow. You can still order from the Restaurants and Cart pages.", status=503)


def _latest(db: Db, user_id: UUID, lock: bool = False) -> Conversation | None:
    query = (select(Conversation).where(Conversation.user_id == user_id)
             .order_by(Conversation.created_at.desc(), Conversation.id.desc()).limit(1))
    return db.scalars(query.with_for_update() if lock else query).first()


def new_conversation(db: Db, user_id: UUID) -> Conversation:
    profiles.get_profile(db, user_id)  # PROFILE_NOT_SET first, like every chat action
    # clock_timestamp, not now(): two conversations started in one transaction still have an order.
    conv = Conversation(user_id=user_id, created_at=func.clock_timestamp())
    db.add(conv)
    db.flush()
    db.refresh(conv, ["created_at"])
    return conv


def _profile_view(profile) -> dict:
    return {"city": profile.city, "diet": profile.diet, "allergens": list(profile.allergens),
            "budget": profile.default_budget}


def yes_may_name(pending: dict | None) -> frozenset[str]:
    """Words a yes to this question may contain besides the usual ones: the dish names it asks about
    ("ye thali order kar do"), and "cancel" for a cancel ("haan cancel kar do")."""
    if not pending:
        return frozenset()
    names = [pending.get("name") or ""] + [i.get("name") or "" for i in pending.get("items") or []]
    found = {w for n in names for w in re.findall(r"[a-z]+", n.lower())}
    extra = {"cancel"} if pending["kind"] == "cancel" else {"add"} if pending["kind"] in BUTTON_KINDS else set()
    return frozenset(found | extra)


def decide(pending: dict | None, message: str, confirm_preview: int | None,
           answer: tuple[str, int] | None = None) -> tuple[str | None, str | None]:
    """(action for code, note for the model) for a message, given the question that was pending.
    answer: a Yes / No button, ("yes" or "no", the id of the reply whose question it answers)."""
    if confirm_preview is not None:
        if pending and pending["kind"] == "order" and pending.get("message_id") == confirm_preview:
            return "place", None
        return "outdated", None
    if answer is not None:
        choice, answer_to = answer
        if pending and pending["kind"] in BUTTON_KINDS and pending.get("message_id") == answer_to:
            return (ACTIONS[pending["kind"]] if choice == "yes" else "declined"), None
        return "stale_question", None
    answer = consent.classify(message, yes_may_name(pending))
    if pending is None:
        return None, NOTES["yes_without_pending"] if answer == consent.YES else None
    if answer == consent.YES:
        return ACTIONS[pending["kind"]], None
    if answer == consent.NO:
        return "declined", None
    return None, NOTES[f"{pending['kind']}_not_a_yes"]


def start_turn(db: Db, user_id: UUID, message: str | None, start_new: bool = False,
               confirm_preview: int | None = None, reorder_dish: str | None = None,
               answer: tuple[str, int] | None = None, voice_auto: bool = False) -> TurnStart:
    """Checks everything before anything runs. Raises AppError; nothing is spent on a refusal.
    Takes the pending question off the conversation: only this message can answer it.

    reorder_dish: an "Order again" chip. The dish must be in the user's orders that weren't cancelled;
    the message shown is written here ("Order Masala Dosa from Dosa Darbar 58 again"), without the id.
    "Same as last time" and the like (guardrails/requests.py) are handled by code, not the model.
    answer: a Yes / No button ("yes" or "no", the reply id); the message is "Yes" or "No".
    voice_auto: the mic sent this message by itself. It never answers a pending question: the question
    stays open as it was, and the reply says to tap Confirm / Yes / No or press Send."""
    profile = profiles.get_profile(db, user_id)
    chip = suggestions.reorder_dish(db, user_id, reorder_dish) if reorder_dish is not None else None
    if chip:
        message = f"Order {chip['name']} from {chip['restaurant']} again"
    _limit(db, user_id)
    conv = None if start_new else _latest(db, user_id, lock=True)
    if conv is None:
        conv = new_conversation(db, user_id)
    typed = not (chip or confirm_preview is not None or answer is not None)
    if typed and (stated := request_rules.stated_allergens(message)):
        carts.add_extra_allergens(db, profile, stated)
    pending, conv.pending = conv.pending, None
    asked_before = None
    if typed and voice_auto and pending:
        conv.pending = pending  # still open, still answered by its own card or a typed message
        return TurnStart(conv.id, user_id, [], _profile_view(profile), carts.get(db, profile), action="held",
                         pending=pending, message=message, keep_pending=pending)
    if chip:
        action, note, pending = "reorder", None, {"kind": "reorder", **chip}
    else:
        action, note = decide(pending, message, confirm_preview, answer)
        if pending and action is None and note:
            asked_before = pending["kind"]
        if action is None and typed and request_rules.asks_for_repeat(message):
            action, note = "repeat_last", None
            pending = {"kind": "repeat_last", "plan": suggestions.repeat_plan(db, user_id)}
    order_request = action is None and typed and request_rules.asks_to_order(message)
    if order_request:
        note = f"{note}\n{NOTES['order_request']}" if note else NOTES["order_request"]
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.role.in_(("user", "assistant")))
                      .order_by(Message.id.desc()).limit(HISTORY_MESSAGES - 1)).all()
    history = [{"role": m.role, "content": m.content} for m in reversed(rows)]
    said = db.scalars(select(Message.content).where(Message.conversation_id == conv.id, Message.role == "user")).all()
    return TurnStart(conv.id, user_id, history, _profile_view(profile), carts.get(db, profile),
                     action=action, pending=pending if action else None, note=note,
                     asked_words=[] if action else request_rules.asked_dish_words(
                         message, catalogue.dish_vocabulary(db)),
                     stated_amounts=request_rules.stated_amounts([*said, message]),
                     message=message,
                     past_orders="none" if action else suggestions.context_text(db, user_id),
                     past_dishes=set() if action else suggestions.past_dish_ids(db, user_id),
                     asked_before=None if action else asked_before, order_request=order_request,
                     order_limit=request_rules.stated_limit(message) if order_request else None)


def dish_ids_in(reply: str) -> list[str]:
    """Dish ids written in brackets in the reply, first mention first, at most MAX_CARDS."""
    ids = list(dict.fromkeys(DISH_ID_IN_TEXT.findall(reply)))
    return ids[:MAX_CARDS]


def _dish_cards(db: Db, user_id: UUID, reply: str) -> list[dict]:
    ids = dish_ids_in(reply)
    if not ids:
        return []
    profile = profiles.get_profile(db, user_id)
    return catalogue.dish_cards(db, profile, ids, carts.get(db, profile)["extra_allergens"])


def clarifying(reply: str) -> tuple[str, bool]:
    """The reply without the [ASK] marker, and whether it was a clarifying question."""
    if not ASK_MARKER.search(reply):
        return reply, False
    return re.sub(r"[ \t]{2,}", " ", ASK_MARKER.sub(" ", reply)).strip(), True


def made_up_dishes(start: TurnStart, reply: str, seen: set[str]) -> list[str]:
    """Dish ids in Genie's reply that it never got from a tool: not returned in this turn, not in the cart,
    and not in the conversation it was shown. Genie may only name dishes the data gave it."""
    known = set(seen) | {i["dish_id"] for i in start.cart["items"]} | start.past_dishes
    for m in start.history:
        known.update(DISH_ID_IN_TEXT.findall(m.get("content") or ""))
    return [d for d in dict.fromkeys(DISH_ID_IN_TEXT.findall(reply)) if d not in known]


def honest_reply(start: TurnStart, reply: str, made_up: list[str]) -> str:
    """The reply without the sentences that name a made-up dish. If nothing is left, or what is left still
    asks something (it may be offering the made-up dish), an honest question instead."""
    bad = set(made_up)
    kept = [s for s in sentences(reply) if not bad & set(DISH_ID_IN_TEXT.findall(s))]
    rest = " ".join(kept)
    if rest and "?" not in rest and not ASK_MARKER.search(rest):
        return rest
    what = " ".join(start.asked_words) if start.asked_words else "a dish for that"
    return f"[ASK] I couldn't find {what} for you here. What else would you like?"


def failed_reply(tools: list[dict]) -> str:
    """What to say when the model stopped answering after tools ran: what was actually done."""
    done = list(dict.fromkeys(DONE_PHRASES[t["name"]] for t in tools if t["ok"] and t["name"] in DONE_PHRASES))
    did = (" Before that I " + (done[0] if len(done) == 1 else ", ".join(done[:-1]) + " and " + done[-1]) + ".") \
        if done else ""
    return (f"Sorry, I stopped answering partway.{did} Your cart on the right is up to date. "
            "Please try again in a moment.")


def save_turn(db: Db, start: TurnStart, message: str, reply: str, tools: list[dict], llm_calls: list[dict],
              latency_ms: int, cards: dict | None = None, pending: dict | None = None,
              seen_dishes: set[str] | None = None, instructions: Instructions | None = None) -> dict:
    """Saves the user's message and the reply together, with the reply's cards, and the reply's question
    (if any) as the conversation's pending one. The reply's model is the one that answered last; its cost
    adds up every model call at that call's model price.

    seen_dishes: the dish ids the tools returned, for a model's reply (None for a reply written by code).
    A model reply naming any other dish is replaced by an honest one, and nothing it offered stays pending.
    instructions: Genie's private text, for a model's reply. A reply repeating it loses those sentences."""
    cost = sum((cost_usd(c["model"], c["input_tokens"], c["output_tokens"]) for c in llm_calls), Decimal(0))
    calls = [{**c, "cost_usd": str(cost_usd(c["model"], c["input_tokens"], c["output_tokens"]))} for c in llm_calls]
    cards = cards or {}
    leaked = instructions is not None and instructions.repeated_in(reply)
    if leaked:  # first, so the prompt's own example dish doesn't count as a made-up one
        log.warning("Genie repeated its instructions; those sentences were removed")
        reply = instructions.without(reply)
    made_up = made_up_dishes(start, reply, seen_dishes) if seen_dishes is not None else []
    if made_up:
        log.warning("Genie named dishes no tool returned: %s", ", ".join(made_up))
        reply = honest_reply(start, reply, made_up)
        if pending and pending.get("kind") == "add":
            pending = None
    if pending and start.asked_before == pending.get("kind") and pending["kind"] in ASK_AGAIN:
        reply = f"{reply.rstrip()} {ASK_AGAIN[pending['kind']]}"  # asked again: say how to answer
    reply, asked = clarifying(reply)
    user_msg = Message(conversation_id=start.conversation_id, role="user", content=message)
    db.add(user_msg)
    db.flush()  # the user's message gets the smaller id, so history stays in order
    reply_msg = Message(
        conversation_id=start.conversation_id, role="assistant", content=reply,
        tool_trace={"tools": tools, "llm_calls": calls, "dishes": _dish_cards(db, start.user_id, reply),
                    "preview": cards.get("preview"), "order": cards.get("order"),
                    "asked_clarifying_question": asked, **({"made_up_dishes": made_up} if made_up else {}),
                    **({"repeated_instructions": True} if leaked else {})},
        model=llm_calls[-1]["model"] if llm_calls else None,
        input_tokens=sum(c["input_tokens"] for c in llm_calls),
        output_tokens=sum(c["output_tokens"] for c in llm_calls),
        latency_ms=max(0, latency_ms), cost_usd=cost)
    db.add(reply_msg)
    db.flush()
    db.refresh(reply_msg, ["created_at"])
    conv = db.get(Conversation, start.conversation_id, with_for_update=True)
    if start.keep_pending:  # the question stays on the reply that asked it
        conv.pending = start.keep_pending
    else:
        conv.pending = {**pending, "message_id": reply_msg.id} if pending else None
    db.flush()
    return {"message": _message_view(reply_msg), "pending": pending_view(conv.pending)}


def pending_view(pending: dict | None) -> dict | None:
    """What the browser may know about the pending question: its kind and the reply that asked it."""
    return {"kind": pending["kind"], "message_id": pending["message_id"]} if pending else None


def _message_view(m: Message) -> dict:
    trace = (m.tool_trace or {}) if m.role == "assistant" else {}
    view = {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at.isoformat(),
            "tools": trace.get("tools", []), "dishes": trace.get("dishes", []),
            "preview": trace.get("preview"), "order": trace.get("order"),
            "asked_clarifying_question": bool(trace.get("asked_clarifying_question"))}
    if trace.get("made_up_dishes"):  # the reply was replaced (developer view and evals)
        view["made_up_dishes"] = trace["made_up_dishes"]
    if trace.get("repeated_instructions"):
        view["repeated_instructions"] = True
    if m.role == "assistant":  # what the browser may read aloud: built here, never from the trace
        view["spoken"] = speech.spoken_text(m.content, trace.get("preview"))
    if m.role == "assistant":  # who answered and what it cost (no model and 0 when code answered)
        view["usage"] = {"model": m.model, "models": [c["model"] for c in trace.get("llm_calls", [])],
                         "input_tokens": m.input_tokens or 0, "output_tokens": m.output_tokens or 0,
                         "cost_usd": str(m.cost_usd if m.cost_usd is not None else 0),
                         "latency_ms": m.latency_ms or 0}
    return view


# Kept from the browser (login cookie): the full tool trace, which models answered and their cost and timings.
# Access tokens (eval scripts and other clients) get them; the trace is always saved in the database.
TRACE_KEYS = ("tools", "usage", "made_up_dishes", "repeated_instructions")


def browser_message(db: Db, view: dict) -> dict:
    """A message as the browser sees it: the trace replaced by the friendly steps and the "Show details"
    list (services/steps.py), or by nothing when GENIE_SHOW_STEPS is 0."""
    out = {k: v for k, v in view.items() if k not in TRACE_KEYS}
    if view.get("role") == "assistant" and get_settings().genie_show_steps:
        tools = view.get("tools") or []
        out["steps"] = steps.steps(tools, lambda dish_id: catalogue.dish_name(db, dish_id))
        out["details"] = steps.details(tools)
    return out


def browser_step(db: Db, tool: dict) -> dict | None:
    """The live "step" event for one finished tool (its step plus its details), or None when steps are
    switched off."""
    if not get_settings().genie_show_steps:
        return None
    return {**steps.step(tool, lambda dish_id: catalogue.dish_name(db, dish_id)), "detail": steps.detail(tool)}


def latest_conversation(db: Db, user_id: UUID, full_trace: bool = True) -> dict:
    """The user's latest conversation, its messages in the order they were written, and what is pending.
    full_trace=False is the browser's view (browser_message)."""
    conv = _latest(db, user_id)
    if conv is None:
        return {"conversation_id": None, "messages": [], "pending": None}
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.role.in_(("user", "assistant")))
                      .order_by(Message.id.desc()).limit(SHOWN_MESSAGES)).all()
    views = [_message_view(m) for m in reversed(rows)]
    return {"conversation_id": str(conv.id),
            "messages": views if full_trace else [browser_message(db, v) for v in views],
            "pending": pending_view(conv.pending)}
