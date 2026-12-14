"""Allow PAYOS (bank transfer by payOS QR code) as an order payment method.

Revision ID: 0006_payment_method_payos
Revises: 0005_customer_locale
"""

from alembic import op

revision = "0006_payment_method_payos"
down_revision = "0005_customer_locale"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"
# The Enum check from 0002 is named by the metadata convention ck_<table>_<name>.
_NAME = "ck_orders_payment_method"


def _replace(methods: str) -> None:
    op.drop_constraint(op.f(_NAME), "orders", schema=_SCHEMA, type_="check")
    op.create_check_constraint(
        op.f(_NAME), "orders", f"payment_method IN ({methods})", schema=_SCHEMA
    )


def upgrade() -> None:
    _replace("'COD', 'SIMULATED', 'PAYOS'")


def downgrade() -> None:
    # Fails while a PAYOS order exists: such orders cannot be expressed in the old schema.
    _replace("'COD', 'SIMULATED'")
