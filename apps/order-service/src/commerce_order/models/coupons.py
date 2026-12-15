"""Discount codes an admin creates; orders record which one they used and what it took off."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from commerce_order.db import Base
from commerce_order.models._common import Timestamps, UUIDPrimaryKey


class Coupon(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "coupons"
    __table_args__ = (
        UniqueConstraint("code"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9_-]{2,31}$'", name="code_format"),
        CheckConstraint("(percent_off IS NULL) <> (amount_off IS NULL)", name="one_discount_kind"),
        CheckConstraint("percent_off BETWEEN 1 AND 100", name="percent_off_range"),
        CheckConstraint("amount_off > 0", name="amount_off_positive"),
        CheckConstraint(
            "max_discount_amount IS NULL OR (max_discount_amount > 0 AND percent_off IS NOT NULL)",
            name="max_discount_for_percent",
        ),
        CheckConstraint("min_subtotal_amount >= 0", name="min_subtotal_nonnegative"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("usage_limit IS NULL OR usage_limit > 0", name="usage_limit_positive"),
        CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit > 0",
            name="per_customer_limit_positive",
        ),
        CheckConstraint("version >= 0", name="version_nonnegative"),
    )

    code: Mapped[str] = mapped_column(String(32))
    description: Mapped[str | None] = mapped_column(Text)
    percent_off: Mapped[int | None] = mapped_column(Integer)
    amount_off: Mapped[int | None] = mapped_column(BigInteger)
    max_discount_amount: Mapped[int | None] = mapped_column(BigInteger)
    min_subtotal_amount: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # NULL means no limit. Uses are counted from orders, so a cancelled order gives its use back.
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_customer_limit: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
