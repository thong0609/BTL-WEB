"""Order notification emails.

Revision ID: 0002_notification_tables
Revises: 0001_base

The schema is written out explicitly so this revision stays fixed when models change;
later model changes need their own revision.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_notification_tables"
down_revision = "0001_base"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("to_status", sa.String(length=30), nullable=False),
        sa.Column("source_message_id", sa.Uuid(), nullable=False),
        sa.Column("recipient", sa.String(length=320), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("text_body", sa.Text(), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False
        ),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_error", sa.String(length=100), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'SENT', 'FAILED')",
            name=op.f("ck_order_notifications_status_valid"),
        ),
        sa.CheckConstraint(
            "attempt_count >= 0", name=op.f("ck_order_notifications_attempt_count_nonnegative")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_notifications")),
        sa.UniqueConstraint("order_id", "to_status", name="uq_order_notifications_order_status"),
        schema="commerce_notifications",
    )
    op.create_index(
        "ix_order_notifications_status_next_attempt_at",
        "order_notifications",
        ["status", "next_attempt_at"],
        unique=False,
        schema="commerce_notifications",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_order_notifications_status_next_attempt_at",
        table_name="order_notifications",
        schema="commerce_notifications",
    )
    op.drop_table("order_notifications", schema="commerce_notifications")
