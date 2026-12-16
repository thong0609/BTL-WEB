"""Product questions (DEC-31).

A signed-in customer asks; the question is shown to others only once the shop answers it, so a
question nobody checked never reaches the product page. Order keeps them next to the reviews,
with the same shortened author name.
"""

from typing import Literal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import (
    AdminQuestion,
    AdminQuestionPage,
    MyQuestion,
    MyQuestions,
    Question,
    QuestionPage,
)
from commerce_order.clients.catalog import CatalogClient
from commerce_order.domain.transitions import Actor
from commerce_order.models import ProductQuestion
from commerce_order.services.reviews import display_name

QUESTION_PENDING_MAX = 3
QuestionState = Literal["PENDING", "ANSWERED", "HIDDEN"]


def _view(row: ProductQuestion) -> Question:
    return Question(
        id=row.id,
        author_name=row.author_name,
        question=row.question,
        answer=row.answer,
        created_at=row.created_at,
        answered_at=row.answered_at,
    )


def _admin_view(row: ProductQuestion) -> AdminQuestion:
    return AdminQuestion(
        **_view(row).model_dump(by_alias=False),
        product_id=row.product_id,
        product_name=row.product_name,
        customer_id=row.customer_id,
        is_hidden=row.is_hidden,
    )


def _shown(product_id: UUID) -> Select[ProductQuestion]:
    return select(ProductQuestion).where(
        ProductQuestion.product_id == product_id,
        ProductQuestion.answer.is_not(None),
        ProductQuestion.is_hidden.is_(False),
    )


class QuestionStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def page(self, product_id: UUID, *, page: int, page_size: int) -> QuestionPage:
        """Answered, visible questions; the latest answered first."""
        shown = _shown(product_id)
        total = await self.session.scalar(select(func.count()).select_from(shown.subquery()))
        rows = await self.session.scalars(
            shown.order_by(ProductQuestion.answered_at.desc(), ProductQuestion.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return QuestionPage(
            items=[_view(row) for row in rows], page=page, page_size=page_size, total=total or 0
        )

    def _own(self, actor: Actor, product_id: UUID) -> Select[ProductQuestion]:
        return select(ProductQuestion).where(
            ProductQuestion.product_id == product_id, ProductQuestion.customer_id == actor.user_id
        )

    async def _pending(self, actor: Actor, product_id: UUID) -> int:
        query = self._own(actor, product_id).where(
            ProductQuestion.answer.is_(None), ProductQuestion.is_hidden.is_(False)
        )
        return await self.session.scalar(select(func.count()).select_from(query.subquery())) or 0

    async def mine(self, actor: Actor, product_id: UUID) -> MyQuestions:
        rows = await self.session.scalars(
            self._own(actor, product_id).order_by(
                ProductQuestion.created_at.desc(), ProductQuestion.id
            )
        )
        items = [
            MyQuestion(**_view(row).model_dump(by_alias=False), is_hidden=row.is_hidden)
            for row in rows
        ]
        return MyQuestions(
            items=items, can_ask=await self._pending(actor, product_id) < QUESTION_PENDING_MAX
        )

    async def ask(
        self,
        actor: Actor,
        product_id: UUID,
        question: str,
        catalog: CatalogClient,
        request_id: str,
    ) -> MyQuestion:
        # Only a product on sale; Catalog answers 404 for anything else.
        product = (await catalog.products([product_id], request_id))[product_id]
        async with self.session.begin():
            # One customer's questions on one product are counted under a lock on the customer.
            await self.session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(str(actor.user_id), 0)))
            )
            if await self._pending(actor, product_id) >= QUESTION_PENDING_MAX:
                raise ServiceError(
                    409,
                    "QUESTION_LIMIT",
                    f"At most {QUESTION_PENDING_MAX} unanswered questions per product",
                )
            row = ProductQuestion(
                product_id=product_id,
                product_name=product.name,
                customer_id=actor.user_id,
                author_name=display_name(actor.full_name),
                question=question,
            )
            self.session.add(row)
        await self.session.refresh(row)
        return MyQuestion(**_view(row).model_dump(by_alias=False), is_hidden=False)

    async def admin_page(
        self,
        *,
        page: int,
        page_size: int,
        state: QuestionState | None,
        product_id: UUID | None,
    ) -> AdminQuestionPage:
        query = select(ProductQuestion)
        if state == "PENDING":
            query = query.where(
                ProductQuestion.answer.is_(None), ProductQuestion.is_hidden.is_(False)
            )
        elif state == "ANSWERED":
            query = query.where(
                ProductQuestion.answer.is_not(None), ProductQuestion.is_hidden.is_(False)
            )
        elif state == "HIDDEN":
            query = query.where(ProductQuestion.is_hidden.is_(True))
        if product_id is not None:
            query = query.where(ProductQuestion.product_id == product_id)
        total = await self.session.scalar(select(func.count()).select_from(query.subquery()))
        # Oldest waiting first when answering; otherwise newest first.
        order = (
            (ProductQuestion.created_at.asc(), ProductQuestion.id)
            if state == "PENDING"
            else (ProductQuestion.created_at.desc(), ProductQuestion.id)
        )
        rows = await self.session.scalars(
            query.order_by(*order).offset((page - 1) * page_size).limit(page_size)
        )
        return AdminQuestionPage(
            items=[_admin_view(row) for row in rows],
            page=page,
            page_size=page_size,
            total=total or 0,
        )

    async def _change(self, question_id: UUID, **values: object) -> AdminQuestion:
        async with self.session.begin():
            row = await self.session.get(ProductQuestion, question_id, with_for_update=True)
            if row is None:
                raise ServiceError(404, "NOT_FOUND", "Question not found")
            for name, value in values.items():
                setattr(row, name, value)
            row.updated_at = func.now()
        await self.session.refresh(row)
        return _admin_view(row)

    async def answer(self, question_id: UUID, answer: str) -> AdminQuestion:
        """Answers, or changes the answer; the answer time is the latest change."""
        return await self._change(question_id, answer=answer, answered_at=func.now())

    async def moderate(self, question_id: UUID, *, hidden: bool) -> AdminQuestion:
        return await self._change(question_id, is_hidden=hidden)
