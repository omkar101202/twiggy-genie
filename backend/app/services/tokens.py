"""Access tokens for AI assistants (MCP). The raw token is shown once; the database keeps only its hash.

- A token belongs to one user, has a label, expires (MCP_TOKEN_TTL_DAYS, or a set time for eval
  tokens) and can be revoked. At most MAX_ACTIVE live tokens per user.
- A token only opens /mcp (and /api/chat later). It can never change the profile or create tokens:
  those routes accept the login cookie only.
- Another user's token, or a revoked one, is "not found".
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session as Db

from app.auth.tokens import MCP_PREFIX, hash_token, new_token
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import ApiToken, User
from app.guardrails.untrusted_text import clean_name

MAX_ACTIVE = 10
MAX_LABEL_LENGTH = 60
DEFAULT_LABEL = "AI assistant"
MAX_RAW_LENGTH = 200


def _view(t: ApiToken) -> dict:
    return {"id": str(t.id), "label": t.label, "created_at": t.created_at.isoformat(),
            "expires_at": t.expires_at.isoformat()}


def _live():
    return (ApiToken.revoked_at.is_(None), ApiToken.expires_at > func.now())


def check_label(label) -> str:
    if label is None:
        return DEFAULT_LABEL
    if not isinstance(label, str):
        raise AppError("INVALID_LABEL", "The label must be text.", "Send a short name such as \"Claude Desktop\".",
                       status=422)
    cleaned, _ = clean_name(label, 10_000)  # control and invisible characters removed
    if len(cleaned) > MAX_LABEL_LENGTH:
        raise AppError("INVALID_LABEL", f"The label can have at most {MAX_LABEL_LENGTH} characters.",
                       "Use a shorter name.", status=422)
    return cleaned or DEFAULT_LABEL


def create(db: Db, user_id: UUID, label=None, expires_at: datetime | None = None) -> dict:
    """Returns the token's details, with the raw token included this one time only."""
    label = check_label(label)
    active = db.scalar(select(func.count()).select_from(ApiToken).where(ApiToken.user_id == user_id, *_live()))
    if active >= MAX_ACTIVE:
        raise AppError("TOKEN_LIMIT", f"You already have {MAX_ACTIVE} active tokens.",
                       "Revoke one you no longer use, then create a new one.", status=409)
    raw, hashed = new_token(MCP_PREFIX)
    expires_at = expires_at or datetime.now(timezone.utc) + timedelta(days=get_settings().mcp_token_ttl_days)
    token = ApiToken(user_id=user_id, token_hash=hashed, label=label, expires_at=expires_at)
    db.add(token)
    db.flush()
    db.refresh(token, ["created_at"])
    return {**_view(token), "token": raw}


def list_tokens(db: Db, user_id: UUID) -> list[dict]:
    """Live tokens only (not revoked, not expired), newest first. Never the raw token or its hash."""
    rows = db.scalars(select(ApiToken).where(ApiToken.user_id == user_id, *_live())
                      .order_by(ApiToken.created_at.desc(), ApiToken.id))
    return [_view(t) for t in rows]


def revoke(db: Db, user_id: UUID, token_id) -> dict:
    not_found = AppError("TOKEN_NOT_FOUND", "That token doesn't exist.", "Check your list of tokens.", status=404)
    try:
        tid = UUID(str(token_id))
    except ValueError:
        raise not_found from None
    token = db.scalars(select(ApiToken).where(ApiToken.id == tid, ApiToken.user_id == user_id,
                                              ApiToken.revoked_at.is_(None)).with_for_update()).first()
    if token is None:
        raise not_found
    token.revoked_at = func.now()
    db.flush()
    return {"id": str(token.id), "revoked": True}


def user_for_token(db: Db, raw) -> User | None:
    """The token's user, or None for a missing, unknown, revoked or expired token."""
    if not isinstance(raw, str) or not raw.startswith(MCP_PREFIX) or len(raw) > MAX_RAW_LENGTH:
        return None
    return db.scalar(select(User).join(ApiToken, ApiToken.user_id == User.id)
                     .where(ApiToken.token_hash == hash_token(raw), *_live()))
