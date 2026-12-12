"""payOS payment link fields and order code sequence.

Revision ID: 0003_payos_fields
Revises: 0002_payment_tables
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_payos_fields"
down_revision = "0002_payment_tables"
branch_labels = None
depends_on = None

_PAYOS_CHECK = (
    "(method = 'PAYOS' AND simulation_scenario IS NULL AND collected_by IS NULL "
    "AND collection_operation_id IS NULL AND cancel_operation_id IS NULL AND ("
    "(status = 'PENDING' AND payos_order_code IS NOT NULL "
    "AND payos_checkout_url IS NOT NULL AND succeeded_at IS NULL AND failed_at IS NULL "
    "AND cancelled_at IS NULL AND failure_code IS NULL AND resolve_after IS NULL) "
    "OR (status = 'SUCCEEDED' AND payos_order_code IS NOT NULL AND succeeded_at IS NOT NULL "
    "AND failed_at IS NULL AND cancelled_at IS NULL AND failure_code IS NULL "
    "AND resolve_after IS NULL) "
    "OR (status = 'FAILED' AND payos_order_code IS NOT NULL AND failed_at IS NOT NULL "
    "AND failure_code IS NOT NULL AND succeeded_at IS NULL AND cancelled_at IS NULL "
    "AND resolve_after IS NULL) "
    "OR (status = 'CANCELLED' AND payos_order_code IS NOT NULL AND cancelled_at IS NOT NULL "
    "AND succeeded_at IS NULL AND failed_at IS NULL AND failure_code IS NULL "
    "AND resolve_after IS NULL)"
    "))"
)


def upgrade() -> None:
    op.execute(sa.text("CREATE SEQUENCE commerce_payments.payos_order_code_seq START WITH 1000000000"))
    op.add_column(
        "payment_attempts",
        sa.Column("payos_order_code", sa.BigInteger(), nullable=True),
        schema="commerce_payments",
    )
    op.add_column(
        "payment_attempts",
        sa.Column("payos_payment_link_id", sa.String(length=64), nullable=True),
        schema="commerce_payments",
    )
    op.add_column(
        "payment_attempts",
        sa.Column("payos_checkout_url", sa.Text(), nullable=True),
        schema="commerce_payments",
    )
    op.add_column(
        "payment_attempts",
        sa.Column("payos_expires_at", sa.DateTime(timezone=True), nullable=True),
        schema="commerce_payments",
    )
    op.create_index(
        "uq_payment_attempts_payos_order_code",
        "payment_attempts",
        ["payos_order_code"],
        unique=True,
        schema="commerce_payments",
    )
    op.drop_constraint(
        op.f("ck_payment_attempts_state"),
        "payment_attempts",
        schema="commerce_payments",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_payment_attempts_state"),
        "payment_attempts",
        (
            "(method = 'COD' AND simulation_scenario IS NULL AND payos_order_code IS NULL AND "
            "payos_payment_link_id IS NULL AND payos_checkout_url IS NULL AND payos_expires_at IS "
            "NULL AND ((status = 'AWAITING_COLLECTION' AND collection_operation_id IS NULL AND "
            "cancel_operation_id IS NULL AND collected_by IS NULL AND succeeded_at IS NULL AND "
            "failed_at IS NULL AND cancelled_at IS NULL AND failure_code IS NULL AND "
            "resolve_after IS NULL) OR (status = 'SUCCEEDED' AND collection_operation_id IS NOT "
            "NULL AND collected_by IS NOT NULL AND succeeded_at IS NOT NULL AND failed_at IS NULL "
            "AND cancelled_at IS NULL AND cancel_operation_id IS NULL AND failure_code IS NULL "
            "AND resolve_after IS NULL) OR (status = 'CANCELLED' AND cancel_operation_id IS NOT "
            "NULL AND cancelled_at IS NOT NULL AND collection_operation_id IS NULL AND "
            "collected_by IS NULL AND succeeded_at IS NULL AND failed_at IS NULL AND failure_code "
            "IS NULL AND resolve_after IS NULL))) OR (method = 'SIMULATED' AND payos_order_code "
            "IS NULL AND payos_payment_link_id IS NULL AND payos_checkout_url IS NULL AND "
            "payos_expires_at IS NULL AND collected_by IS NULL AND collection_operation_id IS "
            "NULL AND cancel_operation_id IS NULL AND cancelled_at IS NULL AND "
            "simulation_scenario IS NOT NULL AND ((status = 'PENDING' AND simulation_scenario IN "
            "('DELAYED_SUCCESS', 'DELAYED_FAILURE') AND resolve_after IS NOT NULL AND "
            "succeeded_at IS NULL AND failed_at IS NULL AND failure_code IS NULL) OR (status IN "
            "('SUCCEEDED', 'REFUND_PENDING', 'REFUNDED') AND simulation_scenario IN ('SUCCESS', "
            "'DELAYED_SUCCESS') AND succeeded_at IS NOT NULL AND failed_at IS NULL AND "
            "failure_code IS NULL AND resolve_after IS NULL) OR (status = 'FAILED' AND "
            "simulation_scenario IN ('FAILURE', 'DELAYED_FAILURE') AND failed_at IS NOT NULL "
            "AND failure_code IS NOT NULL AND succeeded_at IS NULL AND resolve_after IS NULL))) "
            f"OR {_PAYOS_CHECK}"
        ),
        schema="commerce_payments",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_payment_attempts_state"),
        "payment_attempts",
        schema="commerce_payments",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_payment_attempts_state"),
        "payment_attempts",
        (
            "(method = 'COD' AND simulation_scenario IS NULL AND ((status = "
            "'AWAITING_COLLECTION' AND collection_operation_id IS NULL AND "
            "cancel_operation_id IS NULL AND collected_by IS NULL AND succeeded_at "
            "IS NULL AND failed_at IS NULL AND cancelled_at IS NULL AND "
            "failure_code IS NULL AND resolve_after IS NULL) OR (status = "
            "'SUCCEEDED' AND collection_operation_id IS NOT NULL AND collected_by "
            "IS NOT NULL AND succeeded_at IS NOT NULL AND failed_at IS NULL AND "
            "cancelled_at IS NULL AND cancel_operation_id IS NULL AND failure_code "
            "IS NULL AND resolve_after IS NULL) OR (status = 'CANCELLED' AND "
            "cancel_operation_id IS NOT NULL AND cancelled_at IS NOT NULL AND "
            "collection_operation_id IS NULL AND collected_by IS NULL AND "
            "succeeded_at IS NULL AND failed_at IS NULL AND failure_code IS NULL "
            "AND resolve_after IS NULL))) OR (method = 'SIMULATED' AND collected_by "
            "IS NULL AND collection_operation_id IS NULL AND cancel_operation_id IS "
            "NULL AND cancelled_at IS NULL AND simulation_scenario IS NOT NULL AND "
            "((status = 'PENDING' AND simulation_scenario IN ('DELAYED_SUCCESS', "
            "'DELAYED_FAILURE') AND resolve_after IS NOT NULL AND succeeded_at IS "
            "NULL AND failed_at IS NULL AND failure_code IS NULL) OR (status IN "
            "('SUCCEEDED', 'REFUND_PENDING', 'REFUNDED') AND simulation_scenario IN "
            "('SUCCESS', 'DELAYED_SUCCESS') AND succeeded_at IS NOT NULL AND "
            "failed_at IS NULL AND failure_code IS NULL AND resolve_after IS NULL) "
            "OR (status = 'FAILED' AND simulation_scenario IN ('FAILURE', "
            "'DELAYED_FAILURE') AND failed_at IS NOT NULL AND failure_code IS NOT "
            "NULL AND succeeded_at IS NULL AND resolve_after IS NULL)))"
        ),
        schema="commerce_payments",
    )
    op.drop_index("uq_payment_attempts_payos_order_code", table_name="payment_attempts", schema="commerce_payments")
    op.drop_column("payment_attempts", "payos_expires_at", schema="commerce_payments")
    op.drop_column("payment_attempts", "payos_checkout_url", schema="commerce_payments")
    op.drop_column("payment_attempts", "payos_payment_link_id", schema="commerce_payments")
    op.drop_column("payment_attempts", "payos_order_code", schema="commerce_payments")
    op.execute(sa.text("DROP SEQUENCE commerce_payments.payos_order_code_seq"))