"""Allow PAYOS as an order payment method."""

import sqlalchemy as sa
from alembic import op

revision = "0004_payment_method_payos"
down_revision = "0003_action_audit"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"
_TABLE = "orders"


def upgrade() -> None:
    op.drop_constraint("payment_method", _TABLE, schema=_SCHEMA, type_="check")
    op.create_check_constraint(
        "payment_method",
        _TABLE,
        sa.text("payment_method IN ('COD', 'SIMULATED', 'PAYOS')"),
        schema=_SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint("payment_method", _TABLE, schema=_SCHEMA, type_="check")
    op.create_check_constraint(
        "payment_method",
        _TABLE,
        sa.text("payment_method IN ('COD', 'SIMULATED')"),
        schema=_SCHEMA,
    )