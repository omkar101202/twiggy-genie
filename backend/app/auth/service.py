"""Account rules: sign up, log in, log out, and find the user behind a session token."""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as Db

from app.auth import passwords
from app.auth.tokens import SESSION_PREFIX, hash_token, new_token
from app.core import rate_limit
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import Session, User

LOGIN_ATTEMPTS_PER_MINUTE = 10
MAX_EMAIL_LENGTH = 254
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalise_email(email: str) -> str:
    """Trimmed and lower-case, so Test@x.com and test@x.com are the same account."""
    return email.strip().lower()


def _check_email(email: str) -> None:
    if len(email) > MAX_EMAIL_LENGTH or not _EMAIL_RE.match(email):
        raise AppError("INVALID_EMAIL", "That email address is not valid.", "Check the address and try again.",
                       status=422)


def _check_password(password: str) -> None:
    if len(password) < passwords.MIN_LENGTH:
        raise AppError("PASSWORD_TOO_SHORT", f"Passwords need at least {passwords.MIN_LENGTH} characters.",
                       "Choose a longer password.", status=422)
    if len(password) > passwords.MAX_LENGTH:
        raise AppError("PASSWORD_TOO_LONG", f"Passwords can have at most {passwords.MAX_LENGTH} characters.",
                       "Choose a shorter password.", status=422)


def _start_session(db: Db, user: User) -> tuple[str, datetime]:
    """Stores the token's hash and returns the raw token and its expiry."""
    raw, hashed = new_token(SESSION_PREFIX)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=get_settings().session_ttl_hours)
    db.add(Session(user_id=user.id, token_hash=hashed, expires_at=expires_at))
    db.flush()
    return raw, expires_at


def signup(db: Db, email: str, password: str) -> tuple[User, str, datetime]:
    email = normalise_email(email)
    _check_email(email)
    _check_password(password)
    user = User(email=email, password_hash=passwords.hash_password(password))
    try:
        with db.begin_nested():
            db.add(user)
            db.flush()
    except IntegrityError:
        raise AppError("EMAIL_TAKEN", "An account with that email already exists.", "Log in instead.",
                       status=409) from None
    raw, expires_at = _start_session(db, user)
    return user, raw, expires_at


def login(db: Db, email: str, password: str) -> tuple[User, str, datetime]:
    email = normalise_email(email)
    # Counted per email only, before the password is checked, and kept even if this attempt fails.
    rate_limit.hit(db, f"login:{email}", LOGIN_ATTEMPTS_PER_MINUTE)
    user = db.scalar(select(User).where(User.email == email))
    # Same message for an unknown email and a wrong password, so nobody can probe which emails exist.
    if not passwords.verify_password(user.password_hash if user else None, password):
        raise AppError("INVALID_CREDENTIALS", "Email or password is wrong.", "Check both and try again.",
                       status=401)
    raw, expires_at = _start_session(db, user)
    return user, raw, expires_at


def logout(db: Db, raw_token: str | None) -> None:
    """Deletes the session row, so the token stops working even if someone kept a copy."""
    if raw_token:
        db.execute(delete(Session).where(Session.token_hash == hash_token(raw_token)))


def user_for_session(db: Db, raw_token: str | None) -> User | None:
    """The logged-in user, or None for a missing, unknown or expired token."""
    if not raw_token:
        return None
    return db.scalar(select(User).join(Session, Session.user_id == User.id).where(
        Session.token_hash == hash_token(raw_token), Session.expires_at > func.now()))
