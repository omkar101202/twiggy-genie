"""Chat rules: who may send what, how much history the model sees, and what gets saved.

- A message is 1 to MAX_MESSAGE_CHARS characters. At most CHAT_RATE_PER_MINUTE messages a minute per user.
- All users together may spend LLM_DAILY_SPEND_CAP_USD a day (India time), counted from the cost saved
  on messages. Once reached, Genie rests until tomorrow; the rest of the site keeps working.
- The model sees the last HISTORY_MESSAGES messages of the conversation, the current one included.
- A turn is saved only when it finished: the user's message and Genie's reply, together, with the tool
  trace, the model that answered, tokens, time and cost at that model's list price. If the model failed
  before any tool ran, nothing is saved. If it failed after tools ran (the cart may have changed), the
  reply saved is a short apology with the trace, never half an answer.
- Each user sees only their own conversations. "New conversation" starts an empty one.
- Genie writes a dish's id in brackets after its name ("Masala Dosa [D2101]"). The reply's dish cards are
  built from those ids out of the database, checked for this user like a menu, never from the model's text.
"""
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as Db

from app.core import rate_limit
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import Conversation, Message
from app.services import cart as carts
from app.services import catalogue, profiles

MAX_MESSAGE_CHARS = 1000
MAX_CARDS = 6
DISH_ID_IN_TEXT = re.compile(r"\[(D\d{4})\]")
HISTORY_MESSAGES = 20
SHOWN_MESSAGES = 100  # GET /api/chat returns at most this many, the latest
FAILED_REPLY = ("Sorry, I couldn't finish that because the assistant stopped answering. "
                "Your cart on the right is up to date. Please try again in a moment.")
UNAVAILABLE = AppError("GENIE_UNAVAILABLE", "Genie can't answer right now.",
                       "Try again in a minute. You can still order from the Restaurants and Cart pages.", status=503)


@dataclass
class TurnStart:
    conversation_id: UUID
    user_id: UUID
    history: list[dict]  # earlier messages for the model, oldest first
    profile: dict
    cart: dict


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


def _latest(db: Db, user_id: UUID) -> Conversation | None:
    return db.scalars(select(Conversation).where(Conversation.user_id == user_id)
                      .order_by(Conversation.created_at.desc(), Conversation.id.desc()).limit(1)).first()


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


def start_turn(db: Db, user_id: UUID, message: str, start_new: bool = False) -> TurnStart:
    """Checks everything before the model is called. Raises AppError; nothing is spent on a refusal."""
    profile = profiles.get_profile(db, user_id)
    _limit(db, user_id)
    conv = None if start_new else _latest(db, user_id)
    if conv is None:
        conv = new_conversation(db, user_id)
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.role.in_(("user", "assistant")))
                      .order_by(Message.id.desc()).limit(HISTORY_MESSAGES - 1)).all()
    history = [{"role": m.role, "content": m.content} for m in reversed(rows)]
    return TurnStart(conv.id, user_id, history, _profile_view(profile), carts.get(db, profile))


def dish_ids_in(reply: str) -> list[str]:
    """Dish ids written in brackets in the reply, first mention first, at most MAX_CARDS."""
    ids = list(dict.fromkeys(DISH_ID_IN_TEXT.findall(reply)))
    return ids[:MAX_CARDS]


def _cards(db: Db, user_id: UUID, reply: str) -> list[dict]:
    ids = dish_ids_in(reply)
    if not ids:
        return []
    profile = profiles.get_profile(db, user_id)
    return catalogue.dish_cards(db, profile, ids, carts.get(db, profile)["extra_allergens"])


def save_turn(db: Db, start: TurnStart, message: str, reply: str, tools: list[dict], llm_calls: list[dict],
              latency_ms: int) -> dict:
    """Saves the user's message and the reply together, with the reply's dish cards. The reply's model is the
    one that answered last; its cost adds up every model call at that call's model price."""
    cost = sum((cost_usd(c["model"], c["input_tokens"], c["output_tokens"]) for c in llm_calls), Decimal(0))
    calls = [{**c, "cost_usd": str(cost_usd(c["model"], c["input_tokens"], c["output_tokens"]))} for c in llm_calls]
    user_msg = Message(conversation_id=start.conversation_id, role="user", content=message)
    db.add(user_msg)
    db.flush()  # the user's message gets the smaller id, so history stays in order
    reply_msg = Message(
        conversation_id=start.conversation_id, role="assistant", content=reply,
        tool_trace={"tools": tools, "llm_calls": calls, "dishes": _cards(db, start.user_id, reply)},
        model=llm_calls[-1]["model"] if llm_calls else None,
        input_tokens=sum(c["input_tokens"] for c in llm_calls),
        output_tokens=sum(c["output_tokens"] for c in llm_calls),
        latency_ms=max(0, latency_ms), cost_usd=cost)
    db.add(reply_msg)
    db.flush()
    db.refresh(reply_msg, ["created_at"])
    return _message_view(reply_msg)


def _message_view(m: Message) -> dict:
    trace = (m.tool_trace or {}) if m.role == "assistant" else {}
    return {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at.isoformat(),
            "tools": trace.get("tools", []), "dishes": trace.get("dishes", [])}


def latest_conversation(db: Db, user_id: UUID) -> dict:
    """The user's latest conversation, its messages in the order they were written."""
    conv = _latest(db, user_id)
    if conv is None:
        return {"conversation_id": None, "messages": []}
    rows = db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.role.in_(("user", "assistant")))
                      .order_by(Message.id.desc()).limit(SHOWN_MESSAGES)).all()
    return {"conversation_id": str(conv.id), "messages": [_message_view(m) for m in reversed(rows)]}
