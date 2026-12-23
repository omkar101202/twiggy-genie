"""Settings come only from environment variables (or a local .env), so the same code runs locally and on Vercel."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore", env_ignore_empty=True)

    app_env: str = "development"
    database_url: str = ""
    # Direct (non-pooled) connection for migrations and seeding. Falls back to database_url.
    database_url_direct: str = ""

    # Login sessions: how long they last, and whether the cookie is HTTPS-only (true when live).
    session_ttl_hours: int = 168
    session_cookie_secure: bool = False

    # Demo mode: every order is delivered in this many minutes (status, timeline and minutes left).
    # Empty or 0 means real ETAs. The order's saved eta_minutes always stays the real ETA.
    demo_delivery_minutes: int | None = None

    # MCP at /mcp: Host headers it accepts (comma-separated, "host:*" means any port), and token lifetime.
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*"
    mcp_token_ttl_days: int = 30

    # POST /api/eval/token for the judges' tests.
    eval_token_enabled: bool = True
    eval_token_expires_at: datetime = datetime(2027, 2, 28, 23, 59, 59, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    eval_token_rate_per_minute: int = 120  # never below 60
    eval_user_max_age_days: int = 7  # for the cleanup command, which never runs by itself

    # Genie's language model: Gemini through its OpenAI-compatible endpoint. The fallback model is used
    # when the main one answers 429 or 503, or doesn't answer within llm_timeout_seconds.
    # Prices are list prices in USD per million tokens, one pair per model (cost is counted even on a free tier).
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_fallback_model: str = ""
    llm_price_input_per_mtok: float = 0.0
    llm_price_output_per_mtok: float = 0.0
    llm_fallback_price_input_per_mtok: float = 0.0
    llm_fallback_price_output_per_mtok: float = 0.0
    llm_timeout_seconds: float = 20.0
    llm_daily_spend_cap_usd: float = 2.0  # all users together, per day (India time)
    chat_rate_per_minute: int = 20  # per user
    # Under each Genie reply in the browser: 1 = short friendly steps on one line, 0 = none.
    genie_show_steps: int = 1

    @property
    def allowed_hosts(self) -> list[str]:
        return [h.strip() for h in self.mcp_allowed_hosts.split(",") if h.strip()]

    @property
    def migration_url(self) -> str:
        return self.database_url_direct or self.database_url


def normalise_db_url(url: str) -> str:
    """Neon gives postgres:// or postgresql:// URLs; SQLAlchemy needs the psycopg driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
