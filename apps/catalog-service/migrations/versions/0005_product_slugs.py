"""Slugs a product had before, so old product links still lead to it (SEO).

Revision ID: 0005_product_slugs
Revises: 0004_price_history
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_product_slugs"
down_revision = "0004_price_history"
branch_labels = None
depends_on = None

SCHEMA = "commerce_catalog"


def upgrade() -> None:
    op.create_table(
        "product_slugs",
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            [f"{SCHEMA}.products.id"],
            name=op.f("fk_product_slugs_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("slug", name=op.f("pk_product_slugs")),
        schema=SCHEMA,
    )
    op.create_index("ix_product_slugs_product_id", "product_slugs", ["product_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("product_slugs", schema=SCHEMA)
