"""Order headers, immutable purchase snapshots and append-only status history."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from commerce_order.db import SPEC, Base
from commerce_order.domain.enums import OrderStatus, PaymentMethod, PaymentStatus
from commerce_order.models._common import CreatedAt, Timestamps, UUIDPrimaryKey, enum_type


class HistoryActorType(StrEnum):
    CUSTOMER = "CUSTOMER"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class OrderRecord(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("order_number"),
        CheckConstraint("subtotal_amount >= 0", name="subtotal_nonnegative"),
        CheckConstraint("shipping_fee_amount >= 0", name="shipping_fee_nonnegative"),
        CheckConstraint("total_amount >= 0", name="total_nonnegative"),
        CheckConstraint(
            "total_amount = subtotal_amount - discount_amount + shipping_fee_amount",
            name="total_sum",
        ),
        CheckConstraint(
            "discount_amount BETWEEN 0 AND subtotal_amount", name="discount_within_subtotal"
        ),
        CheckConstraint(
            "(coupon_id IS NULL) = (coupon_code IS NULL)"
            " AND (coupon_id IS NOT NULL OR discount_amount = 0)",
            name="coupon_snapshot",
        ),
        CheckConstraint("currency = 'VND'", name="currency_vnd"),
        CheckConstraint("customer_locale IN ('vi', 'en')", name="customer_locale_valid"),
        CheckConstraint(
            "(shipping_province_code IS NULL) = (shipping_ward_code IS NULL)",
            name="shipping_place_complete",
        ),
        CheckConstraint("version >= 0", name="version_nonnegative"),
        CheckConstraint("payment_version >= 0", name="payment_version_nonnegative"),
        Index("ix_orders_customer_created_id", "customer_id", "created_at", "id"),
        Index("ix_orders_status_created_id", "status", "created_at", "id"),
        Index("ix_orders_created_id", "created_at", "id"),
        Index(
            "ix_orders_coupon_id_customer_id",
            "coupon_id",
            "customer_id",
            postgresql_where=text("coupon_id IS NOT NULL"),
        ),
    )

    order_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[UUID] = mapped_column(Uuid)
    # Where order notifications go; NULL for orders placed before it was recorded.
    customer_email: Mapped[str | None] = mapped_column(String(320))
    # Language of the order emails ("vi" or "en"); older orders were all Vietnamese.
    customer_locale: Mapped[str] = mapped_column(
        String(5), default="vi", server_default=text("'vi'")
    )
    status: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus, "status"))
    payment_method: Mapped[PaymentMethod] = mapped_column(
        enum_type(PaymentMethod, "payment_method", 20)
    )
    payment_id: Mapped[UUID | None] = mapped_column(Uuid)
    payment_status: Mapped[PaymentStatus | None] = mapped_column(
        enum_type(PaymentStatus, "payment_status")
    )
    payment_version: Mapped[int | None] = mapped_column(Integer)
    recipient_name: Mapped[str] = mapped_column(String(150))
    recipient_phone: Mapped[str] = mapped_column(String(30))
    # The full address as written for the order; the codes are NULL on orders placed before
    # provinces and wards were recorded.
    shipping_address: Mapped[str] = mapped_column(Text)
    shipping_province_code: Mapped[str | None] = mapped_column(String(2))
    shipping_ward_code: Mapped[str | None] = mapped_column(String(5))
    customer_note: Mapped[str | None] = mapped_column(Text)
    subtotal_amount: Mapped[int] = mapped_column(BigInteger)
    shipping_fee_amount: Mapped[int] = mapped_column(BigInteger)
    # The coupon used, and the code as typed then: the coupon may be edited later.
    coupon_id: Mapped[UUID | None] = mapped_column(ForeignKey(f"{SPEC.schema}.coupons.id"))
    coupon_code: Mapped[str | None] = mapped_column(String(32))
    discount_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    total_amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'VND'"))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    rejection_code: Mapped[str | None] = mapped_column(String(64))
    requires_attention: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    exception_note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderItem(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_items_order_product"),
        UniqueConstraint("order_id", "product_sku", name="uq_order_items_order_sku"),
        CheckConstraint("quantity BETWEEN 1 AND 999", name="quantity_range"),
        CheckConstraint("catalog_version >= 0", name="catalog_version_nonnegative"),
        CheckConstraint("unit_price_amount >= 0", name="unit_price_nonnegative"),
        CheckConstraint("line_total_amount >= 0", name="line_total_nonnegative"),
        CheckConstraint(
            "line_total_amount = unit_price_amount * quantity", name="line_total_product"
        ),
    )

    order_id: Mapped[UUID] = mapped_column(ForeignKey(f"{SPEC.schema}.orders.id"))
    product_id: Mapped[UUID] = mapped_column(Uuid)
    product_sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(200))
    catalog_version: Mapped[int] = mapped_column(Integer)
    unit_price_amount: Mapped[int] = mapped_column(BigInteger)
    quantity: Mapped[int] = mapped_column(Integer)
    line_total_amount: Mapped[int] = mapped_column(BigInteger)


class OrderStatusHistory(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "order_status_history"
    __table_args__ = (
        Index("ix_order_status_history_order_created_id", "order_id", "created_at", "id"),
    )

    order_id: Mapped[UUID] = mapped_column(ForeignKey(f"{SPEC.schema}.orders.id"))
    from_status: Mapped[OrderStatus | None] = mapped_column(enum_type(OrderStatus, "from_status"))
    to_status: Mapped[OrderStatus] = mapped_column(enum_type(OrderStatus, "to_status"))
    actor_type: Mapped[HistoryActorType] = mapped_column(
        enum_type(HistoryActorType, "actor_type", 20)
    )
    actor_id: Mapped[UUID | None] = mapped_column(Uuid)
    reason: Mapped[str | None] = mapped_column(Text)
    correlation_id: Mapped[UUID] = mapped_column(Uuid)
    message_id: Mapped[UUID | None] = mapped_column(Uuid)
