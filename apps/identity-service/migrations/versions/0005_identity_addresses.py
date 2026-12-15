"""Address book: saved delivery addresses, at most one default per user.

Revision ID: 0005_identity_addresses
Revises: 0004_identity_password_reset
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_identity_addresses"
down_revision = "0004_identity_password_reset"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_identity"


def upgrade() -> None:
    op.create_table(
        "user_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(40), nullable=True),
        sa.Column("recipient_name", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(16), nullable=False),
        sa.Column("province_code", sa.String(2), nullable=False),
        sa.Column("ward_code", sa.String(5), nullable=False),
        sa.Column("street_address", sa.String(300), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "province_code ~ '^[0-9]{2}$'", name=op.f("ck_user_addresses_province_code_format")
        ),
        sa.CheckConstraint(
            "ward_code ~ '^[0-9]{5}$'", name=op.f("ck_user_addresses_ward_code_format")
        ),
        sa.CheckConstraint(
            "phone ~ '^[+]?[0-9]{8,15}$'", name=op.f("ck_user_addresses_phone_format")
        ),
        sa.CheckConstraint(
            "length(recipient_name) >= 1", name=op.f("ck_user_addresses_recipient_name_nonempty")
        ),
        sa.CheckConstraint(
            "length(street_address) >= 1", name=op.f("ck_user_addresses_street_address_nonempty")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{_SCHEMA}.users.id"],
            name=op.f("fk_user_addresses_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_addresses")),
        schema=_SCHEMA,
    )
    op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"], schema=_SCHEMA)
    op.create_index(
        "uq_user_addresses_one_default_per_user",
        "user_addresses",
        ["user_id"],
        unique=True,
        schema=_SCHEMA,
        postgresql_where=sa.text("is_default"),
    )


def downgrade() -> None:
    op.drop_table("user_addresses", schema=_SCHEMA)
