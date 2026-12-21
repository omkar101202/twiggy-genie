"""Cart items: at most 20 of one dish, enforced by Postgres as well as the cart service.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(op.f("ck_cart_items_quantity_at_most_20"), "cart_items", "quantity <= 20")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_cart_items_quantity_at_most_20"), "cart_items", type_="check")
