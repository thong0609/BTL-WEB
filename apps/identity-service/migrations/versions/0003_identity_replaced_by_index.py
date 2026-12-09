"""Index the self-referencing refresh_sessions.replaced_by_id foreign key."""

from alembic import op

revision = "0003_identity_replaced_by_index"
down_revision = "0002_identity_auth_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_refresh_sessions_replaced_by_id",
        "refresh_sessions",
        ["replaced_by_id"],
        schema="commerce_identity",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_refresh_sessions_replaced_by_id",
        table_name="refresh_sessions",
        schema="commerce_identity",
    )
