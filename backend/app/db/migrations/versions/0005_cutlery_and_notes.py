"""Cutlery and notes for the restaurant, set on the cart page and saved with the order.

- carts and orders get `cutlery` (false by default) and `notes` (empty by default, at most 200 characters).
- Both are NOT NULL: "no notes" is an empty string.
- Placing an order copies them from the cart; placing or emptying the cart resets the cart's values.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-23
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TABLES = ("carts", "orders")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("cutlery", sa.Boolean(), server_default=sa.text("false"), nullable=False))
        op.add_column(table, sa.Column("notes", sa.Text(), server_default=sa.text("''"), nullable=False))
        op.create_check_constraint(op.f(f"ck_{table}_notes_at_most_200"), table, "char_length(notes) <= 200")


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint(op.f(f"ck_{table}_notes_at_most_200"), table, type_="check")
        op.drop_column(table, "notes")
        op.drop_column(table, "cutlery")
