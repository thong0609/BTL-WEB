"""Record the customer's email on new orders, for order status notifications.

Revision ID: 0004_customer_email
Revises: 0003_action_audit
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_customer_email"
down_revision = "0003_action_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("customer_email", sa.String(length=320), nullable=True),
        schema="commerce_orders",
    )


def downgrade() -> None:
    op.drop_column("orders", "customer_email", schema="commerce_orders")
