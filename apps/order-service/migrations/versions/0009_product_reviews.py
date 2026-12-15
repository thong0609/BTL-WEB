"""Product reviews written by customers who received the product.

Revision ID: 0009_product_reviews
Revises: 0008_shipping_place
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_product_reviews"
down_revision = "0008_shipping_place"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"


def upgrade() -> None:
    op.create_table(
        "product_reviews",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("author_name", sa.String(length=80), nullable=True),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("is_hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_product_reviews_rating_range")),
        sa.CheckConstraint(
            "comment IS NULL OR length(comment) BETWEEN 1 AND 1000",
            name=op.f("ck_product_reviews_comment_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_reviews")),
        sa.UniqueConstraint(
            "product_id", "customer_id", name=op.f("uq_product_reviews_product_id")
        ),
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_product_reviews_product_id_created_at",
        "product_reviews",
        ["product_id", "created_at"],
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_product_reviews_created_at", "product_reviews", ["created_at"], schema=_SCHEMA
    )


def downgrade() -> None:
    op.drop_table("product_reviews", schema=_SCHEMA)
