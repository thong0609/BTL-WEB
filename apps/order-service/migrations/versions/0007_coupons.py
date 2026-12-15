"""Discount codes, and the coupon and discount each order recorded.

Revision ID: 0007_coupons
Revises: 0006_payment_method_payos
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_coupons"
down_revision = "0006_payment_method_payos"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"


def upgrade() -> None:
    op.create_table(
        "coupons",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("percent_off", sa.Integer(), nullable=True),
        sa.Column("amount_off", sa.BigInteger(), nullable=True),
        sa.Column("max_discount_amount", sa.BigInteger(), nullable=True),
        sa.Column(
            "min_subtotal_amount", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "starts_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("per_customer_limit", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "code ~ '^[A-Z0-9][A-Z0-9_-]{2,31}$'", name=op.f("ck_coupons_code_format")
        ),
        sa.CheckConstraint(
            "(percent_off IS NULL) <> (amount_off IS NULL)",
            name=op.f("ck_coupons_one_discount_kind"),
        ),
        sa.CheckConstraint(
            "percent_off BETWEEN 1 AND 100", name=op.f("ck_coupons_percent_off_range")
        ),
        sa.CheckConstraint("amount_off > 0", name=op.f("ck_coupons_amount_off_positive")),
        sa.CheckConstraint(
            "max_discount_amount IS NULL OR (max_discount_amount > 0 AND percent_off IS NOT NULL)",
            name=op.f("ck_coupons_max_discount_for_percent"),
        ),
        sa.CheckConstraint(
            "min_subtotal_amount >= 0", name=op.f("ck_coupons_min_subtotal_nonnegative")
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at > starts_at", name=op.f("ck_coupons_ends_after_start")
        ),
        sa.CheckConstraint(
            "usage_limit IS NULL OR usage_limit > 0", name=op.f("ck_coupons_usage_limit_positive")
        ),
        sa.CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit > 0",
            name=op.f("ck_coupons_per_customer_limit_positive"),
        ),
        sa.CheckConstraint("version >= 0", name=op.f("ck_coupons_version_nonnegative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_coupons")),
        sa.UniqueConstraint("code", name=op.f("uq_coupons_code")),
        schema=_SCHEMA,
    )
    op.add_column("orders", sa.Column("coupon_id", sa.Uuid(), nullable=True), schema=_SCHEMA)
    op.add_column(
        "orders", sa.Column("coupon_code", sa.String(length=32), nullable=True), schema=_SCHEMA
    )
    op.add_column(
        "orders",
        sa.Column("discount_amount", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        schema=_SCHEMA,
    )
    op.create_foreign_key(
        op.f("fk_orders_coupon_id_coupons"),
        "orders",
        "coupons",
        ["coupon_id"],
        ["id"],
        source_schema=_SCHEMA,
        referent_schema=_SCHEMA,
    )
    op.drop_constraint(op.f("ck_orders_total_sum"), "orders", schema=_SCHEMA, type_="check")
    op.create_check_constraint(
        op.f("ck_orders_total_sum"),
        "orders",
        "total_amount = subtotal_amount - discount_amount + shipping_fee_amount",
        schema=_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_orders_discount_within_subtotal"),
        "orders",
        "discount_amount BETWEEN 0 AND subtotal_amount",
        schema=_SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_orders_coupon_snapshot"),
        "orders",
        "(coupon_id IS NULL) = (coupon_code IS NULL)"
        " AND (coupon_id IS NOT NULL OR discount_amount = 0)",
        schema=_SCHEMA,
    )
    op.create_index(
        op.f("ix_orders_coupon_id_customer_id"),
        "orders",
        ["coupon_id", "customer_id"],
        schema=_SCHEMA,
        postgresql_where=sa.text("coupon_id IS NOT NULL"),
    )


def downgrade() -> None:
    # Fails while an order has a discount: its total cannot be expressed in the old schema.
    op.drop_index(op.f("ix_orders_coupon_id_customer_id"), "orders", schema=_SCHEMA)
    op.drop_constraint(op.f("ck_orders_coupon_snapshot"), "orders", schema=_SCHEMA, type_="check")
    op.drop_constraint(
        op.f("ck_orders_discount_within_subtotal"), "orders", schema=_SCHEMA, type_="check"
    )
    op.drop_constraint(op.f("ck_orders_total_sum"), "orders", schema=_SCHEMA, type_="check")
    op.create_check_constraint(
        op.f("ck_orders_total_sum"),
        "orders",
        "total_amount = subtotal_amount + shipping_fee_amount",
        schema=_SCHEMA,
    )
    op.drop_constraint(
        op.f("fk_orders_coupon_id_coupons"), "orders", schema=_SCHEMA, type_="foreignkey"
    )
    op.drop_column("orders", "discount_amount", schema=_SCHEMA)
    op.drop_column("orders", "coupon_code", schema=_SCHEMA)
    op.drop_column("orders", "coupon_id", schema=_SCHEMA)
    op.drop_table("coupons", schema=_SCHEMA)
