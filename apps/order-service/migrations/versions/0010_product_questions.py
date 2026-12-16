"""Product questions asked by customers and answered by the shop.

Revision ID: 0010_product_questions
Revises: 0009_product_reviews
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_product_questions"
down_revision = "0009_product_reviews"
branch_labels = None
depends_on = None

_SCHEMA = "commerce_orders"


def upgrade() -> None:
    op.create_table(
        "product_questions",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("author_name", sa.String(length=80), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "length(question) BETWEEN 1 AND 500",
            name=op.f("ck_product_questions_question_length"),
        ),
        sa.CheckConstraint(
            "answer IS NULL OR length(answer) BETWEEN 1 AND 2000",
            name=op.f("ck_product_questions_answer_length"),
        ),
        sa.CheckConstraint(
            "(answer IS NULL) = (answered_at IS NULL)",
            name=op.f("ck_product_questions_answered_together"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_questions")),
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_product_questions_product_id_answered_at",
        "product_questions",
        ["product_id", "answered_at"],
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_product_questions_customer_id_product_id",
        "product_questions",
        ["customer_id", "product_id"],
        schema=_SCHEMA,
    )
    op.create_index(
        "ix_product_questions_created_at", "product_questions", ["created_at"], schema=_SCHEMA
    )


def downgrade() -> None:
    op.drop_table("product_questions", schema=_SCHEMA)
