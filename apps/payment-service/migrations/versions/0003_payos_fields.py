"""payOS payment link fields and the payOS order code sequence.

Revision ID: 0003_payos_fields
Revises: 0002_payment_tables
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_payos_fields"
down_revision = "0002_payment_tables"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_payments"
_TABLE = "payment_attempts"
_STATE = "ck_payment_attempts_state"
_COLUMNS = ("payos_order_code", "payos_payment_link_id", "payos_checkout_url", "payos_qr_code")

_COD_STATES = (
    "((status = 'AWAITING_COLLECTION' AND collection_operation_id IS NULL "
    "AND cancel_operation_id IS NULL AND collected_by IS NULL AND succeeded_at IS NULL "
    "AND failed_at IS NULL AND cancelled_at IS NULL AND failure_code IS NULL "
    "AND resolve_after IS NULL) "
    "OR (status = 'SUCCEEDED' AND collection_operation_id IS NOT NULL "
    "AND collected_by IS NOT NULL AND succeeded_at IS NOT NULL AND failed_at IS NULL "
    "AND cancelled_at IS NULL AND cancel_operation_id IS NULL AND failure_code IS NULL "
    "AND resolve_after IS NULL) "
    "OR (status = 'CANCELLED' AND cancel_operation_id IS NOT NULL "
    "AND cancelled_at IS NOT NULL AND collection_operation_id IS NULL "
    "AND collected_by IS NULL AND succeeded_at IS NULL AND failed_at IS NULL "
    "AND failure_code IS NULL AND resolve_after IS NULL))"
)
_SIMULATED_STATES = (
    "collected_by IS NULL AND collection_operation_id IS NULL "
    "AND cancel_operation_id IS NULL AND cancelled_at IS NULL "
    "AND simulation_scenario IS NOT NULL AND ("
    "(status = 'PENDING' AND simulation_scenario IN ('DELAYED_SUCCESS', 'DELAYED_FAILURE') "
    "AND resolve_after IS NOT NULL AND succeeded_at IS NULL AND failed_at IS NULL "
    "AND failure_code IS NULL) "
    "OR (status IN ('SUCCEEDED', 'REFUND_PENDING', 'REFUNDED') "
    "AND simulation_scenario IN ('SUCCESS', 'DELAYED_SUCCESS') "
    "AND succeeded_at IS NOT NULL AND failed_at IS NULL AND failure_code IS NULL "
    "AND resolve_after IS NULL) "
    "OR (status = 'FAILED' AND simulation_scenario IN ('FAILURE', 'DELAYED_FAILURE') "
    "AND failed_at IS NOT NULL AND failure_code IS NOT NULL AND succeeded_at IS NULL "
    "AND resolve_after IS NULL))"
)
_NO_PAYOS = (
    "payos_order_code IS NULL AND payos_payment_link_id IS NULL "
    "AND payos_checkout_url IS NULL AND payos_qr_code IS NULL AND payos_expires_at IS NULL"
)
_PAYOS_STATES = (
    "simulation_scenario IS NULL AND collected_by IS NULL "
    "AND collection_operation_id IS NULL AND cancel_operation_id IS NULL AND ("
    "(status = 'PENDING' AND payos_order_code IS NOT NULL "
    "AND payos_checkout_url IS NOT NULL AND payos_expires_at IS NOT NULL "
    "AND succeeded_at IS NULL AND failed_at IS NULL AND cancelled_at IS NULL "
    "AND failure_code IS NULL AND resolve_after IS NULL) "
    "OR (status = 'SUCCEEDED' AND payos_order_code IS NOT NULL "
    "AND succeeded_at IS NOT NULL AND failed_at IS NULL AND cancelled_at IS NULL "
    "AND failure_code IS NULL AND resolve_after IS NULL) "
    "OR (status = 'FAILED' AND payos_order_code IS NOT NULL AND failed_at IS NOT NULL "
    "AND failure_code IS NOT NULL AND succeeded_at IS NULL AND cancelled_at IS NULL "
    "AND resolve_after IS NULL))"
)

_OLD = (
    f"(method = 'COD' AND simulation_scenario IS NULL AND {_COD_STATES}) "
    f"OR (method = 'SIMULATED' AND {_SIMULATED_STATES})"
)
_NEW = (
    f"(method = 'COD' AND simulation_scenario IS NULL AND {_NO_PAYOS} AND {_COD_STATES}) "
    f"OR (method = 'SIMULATED' AND {_NO_PAYOS} AND {_SIMULATED_STATES}) "
    f"OR (method = 'PAYOS' AND {_PAYOS_STATES})"
)


def _replace_state(condition: str) -> None:
    op.drop_constraint(op.f(_STATE), _TABLE, schema=_SCHEMA, type_="check")
    op.create_check_constraint(op.f(_STATE), _TABLE, condition, schema=_SCHEMA)


def upgrade() -> None:
    # payOS order codes are positive integers unique per merchant; start high so they never
    # look like small test codes such as the 123 payOS sends when a webhook is registered.
    op.execute(sa.text(f"CREATE SEQUENCE {_SCHEMA}.payos_order_code_seq START WITH 1000000000"))
    op.add_column(_TABLE, sa.Column("payos_order_code", sa.BigInteger()), schema=_SCHEMA)
    op.add_column(_TABLE, sa.Column("payos_payment_link_id", sa.String(64)), schema=_SCHEMA)
    op.add_column(_TABLE, sa.Column("payos_checkout_url", sa.Text()), schema=_SCHEMA)
    op.add_column(_TABLE, sa.Column("payos_qr_code", sa.Text()), schema=_SCHEMA)
    op.add_column(_TABLE, sa.Column("payos_expires_at", sa.DateTime(timezone=True)), schema=_SCHEMA)
    op.create_index(
        "uq_payment_attempts_payos_order_code",
        _TABLE,
        ["payos_order_code"],
        unique=True,
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_payment_attempts_status_payos_expires_at",
        _TABLE,
        ["status", "payos_expires_at"],
        schema=_SCHEMA,
    )
    _replace_state(_NEW)


def downgrade() -> None:
    # Fails while a PAYOS attempt exists: it cannot be expressed in the old schema.
    _replace_state(_OLD)
    op.drop_index("ix_payment_attempts_status_payos_expires_at", _TABLE, schema=_SCHEMA)
    op.drop_index("uq_payment_attempts_payos_order_code", _TABLE, schema=_SCHEMA)
    op.drop_column(_TABLE, "payos_expires_at", schema=_SCHEMA)
    for column in reversed(_COLUMNS):
        op.drop_column(_TABLE, column, schema=_SCHEMA)
    op.execute(sa.text(f"DROP SEQUENCE {_SCHEMA}.payos_order_code_seq"))
