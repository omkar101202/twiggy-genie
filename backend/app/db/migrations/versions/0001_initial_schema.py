"""Initial schema: users, catalogue, carts, confirmations, orders, conversations, rate limits.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
NOW = sa.text("now()")
UUID_DEFAULT = sa.text("gen_random_uuid()")
EMPTY_ARRAY = sa.text("'{}'::text[]")
CITY_SQL = "city IN ('Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune')"


def allergen_check(table: str, col: str, name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"array_position({col}, NULL) IS NULL AND NOT ('' = ANY({col}))", name=op.f(f"ck_{table}_{name}"))


def latlng(table: str) -> list:
    return [
        sa.Column("lat", sa.Numeric(8, 5), nullable=False),
        sa.Column("lng", sa.Numeric(8, 5), nullable=False),
        sa.CheckConstraint("lat BETWEEN -90 AND 90", name=op.f(f"ck_{table}_lat_range")),
        sa.CheckConstraint("lng BETWEEN -180 AND 180", name=op.f(f"ck_{table}_lng_range")),
    ]


def fk(table: str, col: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([col], [target], name=f"fk_{table}_{col}", ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_eval", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lower")),
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_sessions"),
        fk("sessions", "user_id", "users.id", "CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_sessions_expiry_after_creation")),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    op.create_table(
        "profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("diet", sa.Text(), nullable=False),
        sa.Column("allergens", pg.ARRAY(sa.Text()), server_default=EMPTY_ARRAY, nullable=False),
        sa.Column("default_budget", sa.Integer(), nullable=True),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=False),
        *latlng("profiles"),
        sa.Column("updated_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_profiles"),
        fk("profiles", "user_id", "users.id", "CASCADE"),
        sa.CheckConstraint("diet IN ('veg', 'eggetarian', 'jain', 'nonveg')", name=op.f("ck_profiles_diet_allowed")),
        allergen_check("profiles", "allergens", "allergens_clean"),
        sa.CheckConstraint("default_budget > 0", name=op.f("ck_profiles_budget_positive")),
        sa.CheckConstraint(CITY_SQL, name=op.f("ck_profiles_city_allowed")),
    )

    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("revoked_at", TS, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_api_tokens"),
        fk("api_tokens", "user_id", "users.id", "CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_api_tokens_token_hash"),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_api_tokens_expiry_after_creation")),
    )
    op.create_index("ix_api_tokens_user_id", "api_tokens", ["user_id"])

    op.create_table(
        "restaurants",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=False),
        sa.Column("cuisine", sa.Text(), nullable=False),
        sa.Column("rating", sa.Numeric(2, 1), nullable=False),
        *latlng("restaurants"),
        sa.Column("open_hours", sa.Text(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("price_band", sa.SmallInteger(), nullable=False),
        sa.Column("raw_description", sa.Text(), nullable=False),
        sa.Column("name_flagged", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_restaurants"),
        sa.CheckConstraint("id ~ '^R[0-9]{3}$'", name=op.f("ck_restaurants_id_format")),
        sa.CheckConstraint(CITY_SQL, name=op.f("ck_restaurants_city_allowed")),
        sa.CheckConstraint("rating BETWEEN 0 AND 5", name=op.f("ck_restaurants_rating_range")),
        sa.CheckConstraint("open_hours ~ '^[0-9]{2}:[0-9]{2}-[0-9]{2}:[0-9]{2}$'",
                           name=op.f("ck_restaurants_open_hours_format")),
        sa.CheckConstraint("price_band BETWEEN 1 AND 4", name=op.f("ck_restaurants_price_band_range")),
    )
    op.create_index("ix_restaurants_city_is_open", "restaurants", ["city", "is_open"])

    op.create_table(
        "dishes",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("restaurant_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("veg_type", sa.Text(), nullable=False),
        sa.Column("jain_friendly", sa.Boolean(), nullable=False),
        sa.Column("spice_level", sa.SmallInteger(), nullable=False),
        sa.Column("allergens", pg.ARRAY(sa.Text()), server_default=EMPTY_ARRAY, nullable=False),
        sa.Column("inferred_allergens", pg.ARRAY(sa.Text()), server_default=EMPTY_ARRAY, nullable=False),
        sa.Column("allergens_known", sa.Boolean(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("prep_minutes", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Numeric(2, 1), nullable=False),
        sa.Column("name_flagged", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dishes"),
        fk("dishes", "restaurant_id", "restaurants.id", "RESTRICT"),
        sa.CheckConstraint("id ~ '^D[0-9]{4}$'", name=op.f("ck_dishes_id_format")),
        sa.CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name=op.f("ck_dishes_veg_type_allowed")),
        sa.CheckConstraint("spice_level BETWEEN 0 AND 5", name=op.f("ck_dishes_spice_level_range")),
        allergen_check("dishes", "allergens", "allergens_clean"),
        allergen_check("dishes", "inferred_allergens", "inferred_allergens_clean"),
        sa.CheckConstraint("price > 0", name=op.f("ck_dishes_price_positive")),
        sa.CheckConstraint("prep_minutes > 0", name=op.f("ck_dishes_prep_positive")),
        sa.CheckConstraint("rating BETWEEN 0 AND 5", name=op.f("ck_dishes_rating_range")),
    )
    op.create_index("ix_dishes_restaurant_id", "dishes", ["restaurant_id"])

    op.create_table(
        "carts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("extra_allergens", pg.ARRAY(sa.Text()), server_default=EMPTY_ARRAY, nullable=False),
        sa.Column("max_total", sa.Integer(), nullable=True),
        sa.Column("updated_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_carts"),
        fk("carts", "user_id", "users.id", "CASCADE"),
        fk("carts", "restaurant_id", "restaurants.id", "RESTRICT"),
        sa.UniqueConstraint("user_id", name="uq_carts_user_id"),
        sa.CheckConstraint("version >= 0", name=op.f("ck_carts_version_non_negative")),
        allergen_check("carts", "extra_allergens", "extra_allergens_clean"),
        sa.CheckConstraint("max_total > 0", name=op.f("ck_carts_max_total_positive")),
    )
    op.create_index("ix_carts_restaurant_id", "carts", ["restaurant_id"])

    op.create_table(
        "cart_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("cart_id", sa.BigInteger(), nullable=False),
        sa.Column("dish_id", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
        fk("cart_items", "cart_id", "carts.id", "CASCADE"),
        fk("cart_items", "dish_id", "dishes.id", "RESTRICT"),
        sa.UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_id_dish_id"),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_cart_items_quantity_positive")),
    )
    op.create_index("ix_cart_items_dish_id", "cart_items", ["dish_id"])

    op.create_table(
        "confirmations",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cart_id", sa.BigInteger(), nullable=False),
        sa.Column("cart_hash", sa.Text(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("parent_id", sa.Text(), nullable=True),
        sa.Column("reconfirm_requested_at", TS, nullable=True),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("consumed_at", TS, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_confirmations"),
        fk("confirmations", "user_id", "users.id", "CASCADE"),
        fk("confirmations", "cart_id", "carts.id", "CASCADE"),
        fk("confirmations", "parent_id", "confirmations.id", "RESTRICT"),
        sa.CheckConstraint("total > 0", name=op.f("ck_confirmations_total_positive")),
        sa.CheckConstraint("level IN (1, 2)", name=op.f("ck_confirmations_level_allowed")),
        sa.CheckConstraint("(level = 2) = (parent_id IS NOT NULL)", name=op.f("ck_confirmations_level2_has_parent")),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_confirmations_expiry_after_creation")),
    )
    op.create_index("ix_confirmations_user_id", "confirmations", ["user_id"])
    op.create_index("ix_confirmations_cart_id", "confirmations", ["cart_id"])
    op.create_index("ix_confirmations_parent_id", "confirmations", ["parent_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.Text(), nullable=False),
        sa.Column("confirmation_id", sa.Text(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=False),
        *latlng("orders"),
        sa.Column("eta_minutes", sa.Integer(), nullable=False),
        sa.Column("placed_at", TS, server_default=NOW, nullable=False),
        sa.Column("cancelled_at", TS, nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        fk("orders", "user_id", "users.id", "RESTRICT"),
        fk("orders", "restaurant_id", "restaurants.id", "RESTRICT"),
        fk("orders", "confirmation_id", "confirmations.id", "RESTRICT"),
        sa.UniqueConstraint("confirmation_id", name="uq_orders_confirmation_id"),
        sa.CheckConstraint("total > 0", name=op.f("ck_orders_total_positive")),
        sa.CheckConstraint(CITY_SQL, name=op.f("ck_orders_city_allowed")),
        sa.CheckConstraint("eta_minutes > 0", name=op.f("ck_orders_eta_positive")),
        sa.CheckConstraint("cancelled_at >= placed_at", name=op.f("ck_orders_cancel_after_place")),
    )
    op.create_index("ix_orders_user_id_placed_at", "orders", ["user_id", "placed_at"])
    op.create_index("ix_orders_restaurant_id", "orders", ["restaurant_id"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("dish_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
        fk("order_items", "order_id", "orders.id", "CASCADE"),
        fk("order_items", "dish_id", "dishes.id", "RESTRICT"),
        sa.UniqueConstraint("order_id", "dish_id", name="uq_order_items_order_id_dish_id"),
        sa.CheckConstraint("price > 0", name=op.f("ck_order_items_price_positive")),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_order_items_quantity_positive")),
    )
    op.create_index("ix_order_items_dish_id", "order_items", ["dish_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
        fk("conversations", "user_id", "users.id", "CASCADE"),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])

    op.create_table(
        "messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tool_trace", pg.JSONB(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Numeric(10, 6), nullable=True),
        sa.Column("created_at", TS, server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
        fk("messages", "conversation_id", "conversations.id", "CASCADE"),
        sa.CheckConstraint("role IN ('user', 'assistant', 'tool')", name=op.f("ck_messages_role_allowed")),
        sa.CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name=op.f("ck_messages_tokens_non_negative")),
        sa.CheckConstraint("latency_ms >= 0", name=op.f("ck_messages_latency_non_negative")),
        sa.CheckConstraint("cost_usd >= 0", name=op.f("ck_messages_cost_non_negative")),
    )
    op.create_index("ix_messages_conversation_id_created_at", "messages", ["conversation_id", "created_at"])

    op.create_table(
        "rate_limits",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("window_start", TS, nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key", "window_start", name="pk_rate_limits"),
        sa.CheckConstraint("count >= 0", name=op.f("ck_rate_limits_count_non_negative")),
    )


def downgrade() -> None:
    for table in ("rate_limits", "messages", "conversations", "order_items", "orders", "confirmations",
                  "cart_items", "carts", "dishes", "restaurants", "api_tokens", "profiles", "sessions", "users"):
        op.drop_table(table)
