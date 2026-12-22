"""POST /api/eval/token: a fresh test user with exactly the posted profile, and an access token.

- Every call creates a new user (is_eval = true) that can't log in with a password.
- The profile goes through the same profiles.save_profile rules as the profile page. A missing
  budget means no budget. The address is a placeholder at the average position of the city's
  restaurants.
- The token expires at EVAL_TOKEN_EXPIRES_AT (28 Feb 2027).
- Rate limited across all copies of the app, never below 60 calls a minute.
"""
import secrets

from sqlalchemy.orm import Session as Db

from app.core import rate_limit
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import User
from app.services import profiles, tokens

MIN_RATE_PER_MINUTE = 60
NO_PASSWORD = "!eval-user-no-password"  # not an Argon2 hash, so no password ever matches


def rate_per_minute() -> int:
    return max(MIN_RATE_PER_MINUTE, get_settings().eval_token_rate_per_minute)


def create_eval_user(db: Db, diet, allergens, city, budget=None) -> dict:
    settings = get_settings()
    if not settings.eval_token_enabled:
        raise AppError("EVAL_TOKENS_DISABLED", "Test tokens are turned off on this server.",
                       "Ask the team to set EVAL_TOKEN_ENABLED=true.", status=403)
    rate_limit.hit(db, "eval_token", rate_per_minute())

    # Checked before the user exists, so a bad profile leaves nothing behind.
    fields = {"diet": diet, "allergens": [] if allergens is None else allergens, "city": city, "budget": budget}
    profiles.validate(db, {**fields, "address": "x"})
    city_name = profiles.match_city(city)

    user = User(email=f"eval-{secrets.token_hex(8)}@eval.twiggy.invalid", password_hash=NO_PASSWORD, is_eval=True)
    db.add(user)
    db.flush()
    profiles.save_profile(db, user.id, {**fields, "address": f"Test address, {city_name} (city centre)"})
    token = tokens.create(db, user.id, "eval", expires_at=settings.eval_token_expires_at)
    return {"token": token["token"]}
