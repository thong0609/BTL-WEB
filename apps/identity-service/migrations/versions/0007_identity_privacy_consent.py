"""Consent to the privacy policy (DEC-35): when, and to which version of the policy.

Accounts made before have neither; the web asks them on the Account page.

Revision ID: 0007_identity_privacy_consent
Revises: 0006_identity_email_verification
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_identity_privacy_consent"
down_revision = "0006_identity_email_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("privacy_consent_at", sa.DateTime(timezone=True), nullable=True),
        schema="commerce_identity",
    )
    op.add_column(
        "users",
        sa.Column("privacy_policy_version", sa.String(10), nullable=True),
        schema="commerce_identity",
    )
    op.create_check_constraint(
        op.f("ck_users_privacy_consent_complete"),
        "users",
        "(privacy_consent_at IS NULL) = (privacy_policy_version IS NULL)",
        schema="commerce_identity",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_users_privacy_consent_complete"), "users", schema="commerce_identity"
    )
    op.drop_column("users", "privacy_policy_version", schema="commerce_identity")
    op.drop_column("users", "privacy_consent_at", schema="commerce_identity")
