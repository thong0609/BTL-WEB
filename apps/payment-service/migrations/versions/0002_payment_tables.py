"""Payment tables and the singleton demo configuration.

Revision ID: 0002_payment_tables
Revises: 0001_base

The schema is written out explicitly so this revision stays fixed when models change;
later model changes need their own revision.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_payment_tables"
down_revision = "0001_base"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "demo_configuration",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("payment_scenario", sa.String(length=30), nullable=False),
        sa.Column("refund_scenario", sa.String(length=30), nullable=False),
        sa.Column("delay_seconds", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "payment_scenario IN ('SUCCESS', 'FAILURE', 'DELAYED_SUCCESS', 'DELAYED_FAILURE')",
            name=op.f("ck_demo_configuration_payment_scenario"),
        ),
        sa.CheckConstraint(
            "refund_scenario IN ('SUCCESS', 'DELAYED_SUCCESS', 'FAIL_UNTIL_RETRY')",
            name=op.f("ck_demo_configuration_refund_scenario"),
        ),
        sa.CheckConstraint(
            "delay_seconds BETWEEN 0 AND 300", name=op.f("ck_demo_configuration_delay")
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_demo_configuration_singleton")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_demo_configuration_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demo_configuration")),
        schema="commerce_payments",
    )
    op.create_table(
        "outbox_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_type", sa.String(length=100), nullable=False),
        sa.Column("message_version", sa.Integer(), nullable=False),
        sa.Column("aggregate_type", sa.String(length=50), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("aggregate_version", sa.Integer(), nullable=True),
        sa.Column("exchange_name", sa.String(length=100), nullable=False),
        sa.Column("routing_key", sa.String(length=150), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("causation_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'PUBLISHED', 'NEEDS_ATTENTION')",
            name=op.f("ck_outbox_messages_status"),
        ),
        sa.CheckConstraint("attempt_count >= 0", name=op.f("ck_outbox_messages_attempt_count")),
        sa.CheckConstraint("message_version >= 1", name=op.f("ck_outbox_messages_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_messages")),
        schema="commerce_payments",
    )
    op.create_index(
        "ix_outbox_messages_aggregate",
        "outbox_messages",
        ["aggregate_type", "aggregate_id"],
        unique=False,
        schema="commerce_payments",
    )
    op.create_index(
        "ix_outbox_messages_locked_until",
        "outbox_messages",
        ["locked_until"],
        unique=False,
        schema="commerce_payments",
    )
    op.create_index(
        "ix_outbox_messages_status_next_attempt_at",
        "outbox_messages",
        ["status", "next_attempt_at"],
        unique=False,
        schema="commerce_payments",
    )
    op.create_table(
        "payment_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("simulation_scenario", sa.String(length=30), nullable=True),
        sa.Column("resolve_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("collection_operation_id", sa.Uuid(), nullable=True),
        sa.Column("cancel_operation_id", sa.Uuid(), nullable=True),
        sa.Column("collected_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("succeeded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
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
            name=op.f("ck_payment_attempts_state"),
        ),
        sa.CheckConstraint("currency = 'VND'", name=op.f("ck_payment_attempts_currency")),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_payment_attempts_amount")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_payment_attempts_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_attempts")),
        sa.UniqueConstraint(
            "cancel_operation_id", name=op.f("uq_payment_attempts_cancel_operation_id")
        ),
        sa.UniqueConstraint(
            "collection_operation_id", name=op.f("uq_payment_attempts_collection_operation_id")
        ),
        sa.UniqueConstraint("operation_id", name=op.f("uq_payment_attempts_operation_id")),
        sa.UniqueConstraint("order_id", name=op.f("uq_payment_attempts_order_id")),
        schema="commerce_payments",
    )
    op.create_index(
        "ix_payment_attempts_customer_id_created_at",
        "payment_attempts",
        ["customer_id", "created_at"],
        unique=False,
        schema="commerce_payments",
    )
    op.create_index(
        "ix_payment_attempts_status_resolve_after",
        "payment_attempts",
        ["status", "resolve_after"],
        unique=False,
        schema="commerce_payments",
    )
    op.create_table(
        "processed_messages",
        sa.Column("consumer_name", sa.String(length=100), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("message_type", sa.String(length=100), nullable=False),
        sa.Column("message_version", sa.Integer(), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("consumer_name", "message_id", name=op.f("pk_processed_messages")),
        schema="commerce_payments",
    )
    op.create_table(
        "demo_configuration_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("configuration_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_demo_configuration_history_version")),
        sa.ForeignKeyConstraint(
            ["configuration_id"],
            ["commerce_payments.demo_configuration.id"],
            name=op.f("fk_demo_configuration_history_configuration_id_demo_configuration"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demo_configuration_history")),
        schema="commerce_payments",
    )
    op.create_index(
        "uq_demo_configuration_history_configuration_id_version",
        "demo_configuration_history",
        ["configuration_id", "version"],
        unique=True,
        schema="commerce_payments",
    )
    op.create_table(
        "refund_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("simulation_scenario", sa.String(length=30), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            (
                "(status = 'SUCCEEDED' AND completed_at IS NOT NULL) OR (status IN "
                "('PENDING', 'NEEDS_ATTENTION') AND completed_at IS NULL)"
            ),
            name=op.f("ck_refund_attempts_completion"),
        ),
        sa.CheckConstraint("currency = 'VND'", name=op.f("ck_refund_attempts_currency")),
        sa.CheckConstraint(
            "simulation_scenario IN ('SUCCESS', 'DELAYED_SUCCESS', 'FAIL_UNTIL_RETRY')",
            name=op.f("ck_refund_attempts_scenario"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'SUCCEEDED', 'NEEDS_ATTENTION')",
            name=op.f("ck_refund_attempts_status"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_refund_attempts_amount")),
        sa.CheckConstraint("retry_count >= 0", name=op.f("ck_refund_attempts_retry_count")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_refund_attempts_version")),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["commerce_payments.payment_attempts.id"],
            name=op.f("fk_refund_attempts_payment_id_payment_attempts"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund_attempts")),
        sa.UniqueConstraint("operation_id", name=op.f("uq_refund_attempts_operation_id")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_refund_attempts_payment_id")),
        schema="commerce_payments",
    )
    op.create_table(
        "payment_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("refund_id", sa.Uuid(), nullable=True),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("from_status", sa.String(length=30), nullable=True),
        sa.Column("to_status", sa.String(length=30), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            (
                "(entity_type = 'PAYMENT' AND refund_id IS NULL) OR (entity_type = "
                "'REFUND' AND refund_id IS NOT NULL)"
            ),
            name=op.f("ck_payment_status_history_target"),
        ),
        sa.CheckConstraint(
            "actor_type IN ('SYSTEM', 'ADMIN')", name=op.f("ck_payment_status_history_actor")
        ),
        sa.CheckConstraint(
            "entity_type IN ('PAYMENT', 'REFUND')", name=op.f("ck_payment_status_history_entity")
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["commerce_payments.payment_attempts.id"],
            name=op.f("fk_payment_status_history_payment_id_payment_attempts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["commerce_payments.refund_attempts.id"],
            name=op.f("fk_payment_status_history_refund_id_refund_attempts"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_status_history")),
        schema="commerce_payments",
    )
    op.create_index(
        "ix_payment_status_history_payment_id_created_at",
        "payment_status_history",
        ["payment_id", "created_at"],
        unique=False,
        schema="commerce_payments",
    )
    op.execute(
        sa.text(
            "INSERT INTO commerce_payments.demo_configuration "
            "(id, payment_scenario, refund_scenario, delay_seconds, version, "
            "updated_by, updated_at) "
            "VALUES (1, 'SUCCESS', 'SUCCESS', 0, 1, NULL, CURRENT_TIMESTAMP)"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO commerce_payments.demo_configuration_history "
            "(id, configuration_id, version, snapshot, actor_id, created_at) "
            "VALUES ("
            "'00000000-0000-4000-8000-000000000001', 1, 1, "
            "CAST(:snapshot AS jsonb), NULL, CURRENT_TIMESTAMP)"
        ).bindparams(
            snapshot=('{"paymentScenario":"SUCCESS","refundScenario":"SUCCESS","delaySeconds":0}')
        )
    )


def downgrade() -> None:
    op.drop_index(
        "ix_payment_status_history_payment_id_created_at",
        table_name="payment_status_history",
        schema="commerce_payments",
    )
    op.drop_table("payment_status_history", schema="commerce_payments")
    op.drop_table("refund_attempts", schema="commerce_payments")
    op.drop_index(
        "uq_demo_configuration_history_configuration_id_version",
        table_name="demo_configuration_history",
        schema="commerce_payments",
    )
    op.drop_table("demo_configuration_history", schema="commerce_payments")
    op.drop_table("processed_messages", schema="commerce_payments")
    op.drop_index(
        "ix_payment_attempts_customer_id_created_at",
        table_name="payment_attempts",
        schema="commerce_payments",
    )
    op.drop_index(
        "ix_payment_attempts_status_resolve_after",
        table_name="payment_attempts",
        schema="commerce_payments",
    )
    op.drop_table("payment_attempts", schema="commerce_payments")
    op.drop_index(
        "ix_outbox_messages_aggregate", table_name="outbox_messages", schema="commerce_payments"
    )
    op.drop_index(
        "ix_outbox_messages_locked_until", table_name="outbox_messages", schema="commerce_payments"
    )
    op.drop_index(
        "ix_outbox_messages_status_next_attempt_at",
        table_name="outbox_messages",
        schema="commerce_payments",
    )
    op.drop_table("outbox_messages", schema="commerce_payments")
    op.drop_table("demo_configuration", schema="commerce_payments")
