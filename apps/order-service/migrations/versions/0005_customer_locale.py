"""Record the language the customer ordered in, for the language of order emails.

Revision ID: 0005_customer_locale
Revises: 0004_customer_email
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_customer_locale"
down_revision = "0004_customer_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every existing order was placed in Vietnamese, the only language the web had.
    op.add_column(
        "orders",
        sa.Column("customer_locale", sa.String(length=5), nullable=False, server_default="vi"),
        schema="commerce_orders",
    )
    op.create_check_constraint(
        op.f("ck_orders_customer_locale_valid"),
        "orders",
        "customer_locale IN ('vi', 'en')",
        schema="commerce_orders",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_orders_customer_locale_valid"),
        "orders",
        schema="commerce_orders",
        type_="check",
    )
    op.drop_column("orders", "customer_locale", schema="commerce_orders")
