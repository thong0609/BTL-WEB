"""Product reviews (DEC-25): only a customer whose order for the product was delivered."""

from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from commerce_order.db import Base
from commerce_order.models._common import Timestamps, UUIDPrimaryKey


class ProductReview(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "product_reviews"
    __table_args__ = (
        # One review per customer and product; writing again changes it.
        UniqueConstraint("product_id", "customer_id"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint(
            "comment IS NULL OR length(comment) BETWEEN 1 AND 1000", name="comment_length"
        ),
        Index("ix_product_reviews_product_id_created_at", "product_id", "created_at"),
        Index("ix_product_reviews_created_at", "created_at"),
    )

    product_id: Mapped[UUID] = mapped_column(Uuid)
    customer_id: Mapped[UUID] = mapped_column(Uuid)
    # Shown instead of the account: "T. H. Thông"; null when Identity gave no name.
    author_name: Mapped[str | None] = mapped_column(String(80))
    # The name on the order the customer bought it in, for the admin list.
    product_name: Mapped[str] = mapped_column(String(200))
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    # Hidden by an admin: kept, but not shown or counted.
    is_hidden: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
