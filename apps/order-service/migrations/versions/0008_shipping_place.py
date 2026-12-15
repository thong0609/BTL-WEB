"""Record the province and ward of the delivery address (2025 unit codes).

Revision ID: 0008_shipping_place
Revises: 0007_coupons
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_shipping_place"
down_revision = "0007_coupons"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"


def upgrade() -> None:
    op.add_column(
        "orders", sa.Column("shipping_province_code", sa.String(2), nullable=True), schema=_SCHEMA
    )
    op.add_column(
        "orders", sa.Column("shipping_ward_code", sa.String(5), nullable=True), schema=_SCHEMA
    )
    op.create_check_constraint(
        op.f("ck_orders_shipping_place_complete"),
        "orders",
        "(shipping_province_code IS NULL) = (shipping_ward_code IS NULL)",
        schema=_SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_orders_shipping_place_complete"), "orders", schema=_SCHEMA, type_="check"
    )
    op.drop_column("orders", "shipping_ward_code", schema=_SCHEMA)
    op.drop_column("orders", "shipping_province_code", schema=_SCHEMA)
