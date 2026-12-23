"""Database models. They must match the Alembic migrations exactly (a test compares them)."""
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, ForeignKey, Identity, Index, Integer, MetaData, Numeric,
    PrimaryKeyConstraint, SmallInteger, Text, UniqueConstraint, Uuid, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import DateTime

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}

CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
CITY_SQL = "city IN (" + ", ".join(f"'{c}'" for c in CITIES) + ")"


def allergen_array_check(col: str) -> str:
    """Any allergen text is allowed; only NULL elements and empty strings are rejected."""
    return f"array_position({col}, NULL) IS NULL AND NOT ('' = ANY({col}))"


def latlng_checks() -> tuple[CheckConstraint, CheckConstraint]:
    return (CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
            CheckConstraint("lng BETWEEN -180 AND 180", name="lng_range"))


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


TS = DateTime(timezone=True)
NOW = text("now()")
UUID_DEFAULT = text("gen_random_uuid()")
EMPTY_ARRAY = text("'{}'::text[]")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=UUID_DEFAULT)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    is_eval: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (CheckConstraint("expires_at > created_at", name="expiry_after_creation"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'eggetarian', 'jain', 'nonveg')", name="diet_allowed"),
        CheckConstraint(allergen_array_check("allergens"), name="allergens_clean"),
        CheckConstraint("default_budget > 0", name="budget_positive"),
        CheckConstraint(CITY_SQL, name="city_allowed"),
        *latlng_checks(),
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    diet: Mapped[str] = mapped_column(Text)
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)
    default_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    lat: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    lng: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)


class ApiToken(Base):
    __tablename__ = "api_tokens"
    __table_args__ = (CheckConstraint("expires_at > created_at", name="expiry_after_creation"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=UUID_DEFAULT)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    label: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)
    expires_at: Mapped[datetime] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    # Genie's own short-lived key for one chat turn (migration 0003): hidden from the user's key list.
    internal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("id ~ '^R[0-9]{3}$'", name="id_format"),
        CheckConstraint(CITY_SQL, name="city_allowed"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("open_hours ~ '^[0-9]{2}:[0-9]{2}-[0-9]{2}:[0-9]{2}$'", name="open_hours_format"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band_range"),
        *latlng_checks(),
        Index(None, "city", "is_open"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    cuisine: Mapped[str] = mapped_column(Text)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    lat: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    lng: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    open_hours: Mapped[str] = mapped_column(Text)
    is_open: Mapped[bool] = mapped_column(Boolean)
    price_band: Mapped[int] = mapped_column(SmallInteger)
    raw_description: Mapped[str] = mapped_column(Text)
    name_flagged: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("id ~ '^D[0-9]{4}$'", name="id_format"),
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="veg_type_allowed"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_level_range"),
        CheckConstraint(allergen_array_check("allergens"), name="allergens_clean"),
        CheckConstraint(allergen_array_check("inferred_allergens"), name="inferred_allergens_clean"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("prep_minutes > 0", name="prep_positive"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(Text)
    veg_type: Mapped[str] = mapped_column(Text)
    jain_friendly: Mapped[bool] = mapped_column(Boolean)
    spice_level: Mapped[int] = mapped_column(SmallInteger)
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)
    inferred_allergens: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)
    allergens_known: Mapped[bool] = mapped_column(Boolean)
    price: Mapped[int] = mapped_column(Integer)
    prep_minutes: Mapped[int] = mapped_column(Integer)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    name_flagged: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(allergen_array_check("extra_allergens"), name="extra_allergens_clean"),
        CheckConstraint("max_total > 0", name="max_total_positive"),
        CheckConstraint("char_length(notes) <= 200", name="notes_at_most_200"),  # migration 0005
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    restaurant_id: Mapped[str | None] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    extra_allergens: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)
    max_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cutlery: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))  # migration 0005
    notes: Mapped[str] = mapped_column(Text, server_default=text("''"))  # untrusted; never sent to Genie
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("quantity <= 20", name="quantity_at_most_20"),  # migration 0002
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)


class Confirmation(Base):
    __tablename__ = "confirmations"
    __table_args__ = (
        CheckConstraint("total > 0", name="total_positive"),
        CheckConstraint("level IN (1, 2)", name="level_allowed"),
        CheckConstraint("(level = 2) = (parent_id IS NOT NULL)", name="level2_has_parent"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"), index=True)
    cart_hash: Mapped[str] = mapped_column(Text)
    total: Mapped[int] = mapped_column(Integer)
    level: Mapped[int] = mapped_column(SmallInteger)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("confirmations.id", ondelete="RESTRICT"), nullable=True, index=True)
    reconfirm_requested_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)
    expires_at: Mapped[datetime] = mapped_column(TS)
    consumed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total > 0", name="total_positive"),
        CheckConstraint(CITY_SQL, name="city_allowed"),
        CheckConstraint("eta_minutes > 0", name="eta_positive"),
        CheckConstraint("cancelled_at >= placed_at", name="cancel_after_place"),
        CheckConstraint("char_length(notes) <= 200", name="notes_at_most_200"),  # migration 0005
        *latlng_checks(),
        Index(None, "user_id", "placed_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=UUID_DEFAULT)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id", ondelete="RESTRICT"), index=True)
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id", ondelete="RESTRICT"), unique=True)
    total: Mapped[int] = mapped_column(Integer)
    address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    lat: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    lng: Mapped[Decimal] = mapped_column(Numeric(8, 5))
    eta_minutes: Mapped[int] = mapped_column(Integer)
    placed_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)
    cancelled_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    cutlery: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))  # copied from the cart
    notes: Mapped[str] = mapped_column(Text, server_default=text("''"))  # untrusted; never sent to Genie


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "dish_id"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(Text)
    price: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, server_default=UUID_DEFAULT)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)
    # What Genie is waiting for a yes on (migration 0004); NULL when nothing is pending.
    pending: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'tool')", name="role_allowed"),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="tokens_non_negative"),
        CheckConstraint("latency_ms >= 0", name="latency_non_negative"),
        CheckConstraint("cost_usd >= 0", name="cost_non_negative"),
        Index(None, "conversation_id", "created_at"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    tool_trace: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    model: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=NOW)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    __table_args__ = (
        PrimaryKeyConstraint("key", "window_start"),
        CheckConstraint("count >= 0", name="count_non_negative"),
    )
    key: Mapped[str] = mapped_column(Text)
    window_start: Mapped[datetime] = mapped_column(TS)
    count: Mapped[int] = mapped_column(Integer)
