"""Conversations: `pending`, the one question Genie is waiting on (an order preview, a cancel, or replacing
the cart). Only the user's very next message can answer it; it is cleared when that message arrives.
NULL when nothing is pending.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("pending", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "pending")
