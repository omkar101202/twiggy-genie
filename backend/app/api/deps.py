"""Shared route helpers: the database session and the logged-in user."""
from fastapi import Depends, Request
from sqlalchemy.orm import Session as Db

from app.auth import service
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db
from app.services import tokens

SESSION_COOKIE = "twiggy_session"

# scope="function": the commit finishes before the response is sent.
DbDep = Depends(get_db, scope="function")


def current_user(request: Request, db: Db = DbDep) -> User:
    user = service.user_for_session(db, request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise AppError("NOT_AUTHENTICATED", "You are not logged in.", "Log in and try again.", status=401)
    return user


def _bearer(request: Request) -> str | None:
    scheme, _, raw = request.headers.get("authorization", "").partition(" ")
    return raw.strip() if scheme.lower() == "bearer" and raw.strip() else None


def cookie_or_token_user(request: Request, db: Db = DbDep) -> User:
    """For /api/chat: the login cookie, or a user's access token (eval scripts use eval tokens).
    Genie's own internal keys are refused here, so a turn can never start another turn.
    request.state.by_token says which was used: the full tool trace goes only to access tokens (by_token)."""
    user = service.user_for_session(db, request.cookies.get(SESSION_COOKIE))
    request.state.by_token = False
    if user is None and (raw := _bearer(request)):
        user = tokens.user_for_token(db, raw, allow_internal=False)
        request.state.by_token = user is not None
    if user is None:
        raise AppError("NOT_AUTHENTICATED", "You are not logged in.",
                       "Log in, or send an access token as \"Authorization: Bearer <token>\".", status=401)
    return user
