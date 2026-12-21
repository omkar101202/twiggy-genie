"""Routes for accounts. They check the input shape, call auth.service and set or clear the cookie."""
from datetime import datetime

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session as Db

from app.api.deps import SESSION_COOKIE, DbDep, current_user
from app.auth import service
from app.core.settings import get_settings
from app.db.models import User

router = APIRouter(prefix="/api/auth")


class Credentials(BaseModel):
    email: str
    password: str


def _user_out(user: User) -> dict:
    return {"user": {"id": str(user.id), "email": user.email}}


def _set_cookie(response: Response, raw_token: str, expires_at: datetime) -> None:
    response.set_cookie(
        SESSION_COOKIE, raw_token, expires=expires_at, path="/",
        httponly=True, samesite="lax", secure=get_settings().session_cookie_secure,
    )


@router.post("/signup", status_code=201)
def signup(body: Credentials, response: Response, db: Db = DbDep) -> dict:
    user, raw, expires_at = service.signup(db, body.email, body.password)
    _set_cookie(response, raw, expires_at)
    return _user_out(user)


@router.post("/login")
def login(body: Credentials, response: Response, db: Db = DbDep) -> dict:
    user, raw, expires_at = service.login(db, body.email, body.password)
    _set_cookie(response, raw, expires_at)
    return _user_out(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Db = DbDep) -> dict:
    service.logout(db, request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax",
                           secure=get_settings().session_cookie_secure)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return _user_out(user)
