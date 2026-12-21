"""Shared route helpers: the database session and the logged-in user."""
from fastapi import Depends, Request
from sqlalchemy.orm import Session as Db

from app.auth import service
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db

SESSION_COOKIE = "twiggy_session"

# scope="function": the commit finishes before the response is sent.
DbDep = Depends(get_db, scope="function")


def current_user(request: Request, db: Db = DbDep) -> User:
    user = service.user_for_session(db, request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise AppError("NOT_AUTHENTICATED", "You are not logged in.", "Log in and try again.", status=401)
    return user
