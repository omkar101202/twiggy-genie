"""Access tokens: an `internal` flag for Genie's short-lived keys.

Genie calls /mcp like any assistant, with a key made for one chat turn. Internal keys never appear in
the user's key list, don't count toward the 10-key limit, can't be revoked from the screen and can't
open /api/chat.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("api_tokens", sa.Column("internal", sa.Boolean(), server_default=sa.text("false"), nullable=False))


def downgrade() -> None:
    op.drop_column("api_tokens", "internal")
