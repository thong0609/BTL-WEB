"""Price history and the honest "compare at" price shown when a price goes down.

Revision ID: 0004_price_history
Revises: 0003_product_search

Existing products get one history row starting at their creation: their earlier prices
are unknown, so none of them shows a reduction until its price is cut after this.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_price_history"
down_revision = "0003_product_search"
branch_labels = None
depends_on = None

SCHEMA = "commerce_catalog"


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("compare_at_price_amount", sa.BigInteger(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "products",
        sa.Column(
            "price_started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.execute(f"UPDATE {SCHEMA}.products SET price_started_at = created_at")
    op.create_check_constraint(
        op.f("ck_products_compare_at_above_price"),
        "products",
        "compare_at_price_amount IS NULL OR compare_at_price_amount > price_amount",
        schema=SCHEMA,
    )
    op.create_table(
        "product_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price_amount", sa.BigInteger(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("price_amount >= 0", name=op.f("ck_product_prices_price_nonnegative")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            [f"{SCHEMA}.products.id"],
            name=op.f("fk_product_prices_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_prices")),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_product_prices_product_id_started_at",
        "product_prices",
        ["product_id", "started_at"],
        schema=SCHEMA,
    )
    op.execute(
        f"INSERT INTO {SCHEMA}.product_prices (id, product_id, price_amount, started_at) "
        f"SELECT gen_random_uuid(), id, price_amount, created_at FROM {SCHEMA}.products"
    )


def downgrade() -> None:
    op.drop_table("product_prices", schema=SCHEMA)
    op.drop_constraint(
        op.f("ck_products_compare_at_above_price"), "products", type_="check", schema=SCHEMA
    )
    op.drop_column("products", "price_started_at", schema=SCHEMA)
    op.drop_column("products", "compare_at_price_amount", schema=SCHEMA)
