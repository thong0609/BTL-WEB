"""Product questions (DEC-31): asked by signed-in customers, shown once the shop answers."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from commerce_order.db import Base
from commerce_order.models._common import Timestamps, UUIDPrimaryKey


class ProductQuestion(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "product_questions"
    __table_args__ = (
        CheckConstraint("length(question) BETWEEN 1 AND 500", name="question_length"),
        CheckConstraint(
            "answer IS NULL OR length(answer) BETWEEN 1 AND 2000", name="answer_length"
        ),
        CheckConstraint("(answer IS NULL) = (answered_at IS NULL)", name="answered_together"),
        Index("ix_product_questions_product_id_answered_at", "product_id", "answered_at"),
        Index("ix_product_questions_customer_id_product_id", "customer_id", "product_id"),
        Index("ix_product_questions_created_at", "created_at"),
    )

    product_id: Mapped[UUID] = mapped_column(Uuid)
    # Catalog's name when it was asked, for the admin list.
    product_name: Mapped[str] = mapped_column(String(200))
    customer_id: Mapped[UUID] = mapped_column(Uuid)
    # Shown instead of the account: "T. H. Thông"; null when Identity gave no name.
    author_name: Mapped[str | None] = mapped_column(String(80))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Hidden by an admin: kept, never shown to others.
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
