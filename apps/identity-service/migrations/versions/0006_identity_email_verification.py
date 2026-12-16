"""Email verification (DEC-33): users.email_verified_at and one row per emailed link.

Accounts that existed before are taken as verified: they were made without the rule, and
locking them out of checkout now would punish customers for something never asked of them.

Revision ID: 0006_identity_email_verification
Revises: 0005_identity_addresses
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_identity_email_verification"
down_revision = "0005_identity_addresses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        schema="commerce_identity",
    )
    op.execute("UPDATE commerce_identity.users SET email_verified_at = created_at")
    op.create_table(
        "email_verification_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_email_verification_tokens_token_hash_format"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["commerce_identity.users.id"],
            name=op.f("fk_email_verification_tokens_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_verification_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_email_verification_tokens_token_hash")),
        schema="commerce_identity",
    )
    op.create_index(
        "ix_email_verification_tokens_user_id_used_at",
        "email_verification_tokens",
        ["user_id", "used_at"],
        schema="commerce_identity",
    )
    op.create_index(
        "ix_email_verification_tokens_expires_at",
        "email_verification_tokens",
        ["expires_at"],
        schema="commerce_identity",
    )


def downgrade() -> None:
    op.drop_table("email_verification_tokens", schema="commerce_identity")
    op.drop_column("users", "email_verified_at", schema="commerce_identity")
