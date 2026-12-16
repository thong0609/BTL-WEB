"""Products the shop features on its home page.

Revision ID: 0006_featured_products
Revises: 0005_product_slugs
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_featured_products"
down_revision = "0005_product_slugs"
branch_labels = None
depends_on = None

SCHEMA = "commerce_catalog"


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("is_featured", sa.Boolean(), server_default=sa.false(), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("products", "is_featured", schema=SCHEMA)
