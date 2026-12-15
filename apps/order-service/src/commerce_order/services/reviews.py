"""Product reviews (DEC-25).

Order owns them because Order knows who received what: a customer may review a product once one
of their orders containing it is COMPLETED, checked in the same database as the write. Hidden
reviews are kept but neither shown nor counted.
"""

from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import (
    AdminReview,
    AdminReviewPage,
    MyReview,
    RatingSummary,
    Review,
    ReviewInput,
    ReviewPage,
)
from commerce_order.domain.enums import OrderStatus
from commerce_order.domain.transitions import Actor
from commerce_order.models import OrderItem, OrderRecord, ProductReview

MAX_SUMMARY_PRODUCTS = 100


def display_name(full_name: str | None) -> str | None:
    """'Tô Huy Thông' -> 'T. H. Thông': the given name (last in Vietnamese) and initials."""
    words = (full_name or "").split()
    if not words:
        return None
    shown = " ".join([*(f"{word[0].upper()}." for word in words[:-1]), words[-1]])
    return shown[:80]


def _average(total: int, count: int) -> str | None:
    if count == 0:
        return None
    return str((Decimal(total) / count).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _view(row: ProductReview) -> Review:
    return Review(
        id=row.id,
        author_name=row.author_name,
        rating=row.rating,
        comment=row.comment,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _admin_view(row: ProductReview) -> AdminReview:
    return AdminReview(
        **_view(row).model_dump(by_alias=False),
        product_id=row.product_id,
        product_name=row.product_name,
        customer_id=row.customer_id,
        is_hidden=row.is_hidden,
    )


def _not_allowed() -> ServiceError:
    return ServiceError(
        403, "REVIEW_NOT_ALLOWED", "Only a customer who received the product can review it"
    )


class ReviewStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def summaries(self, product_ids: list[UUID]) -> list[RatingSummary]:
        """Visible reviews only, one entry per product asked (zero when none)."""
        unique = list(dict.fromkeys(product_ids))
        query = (
            select(
                ProductReview.product_id,
                ProductReview.rating,
                func.count().label("n"),
            )
            .where(ProductReview.product_id.in_(unique), ProductReview.is_hidden.is_(False))
            .group_by(ProductReview.product_id, ProductReview.rating)
        )
        counts: dict[UUID, list[int]] = {product: [0] * 5 for product in unique}
        for product_id, rating, n in (await self.session.execute(query)).all():
            counts[product_id][rating - 1] = n
        return [
            RatingSummary(
                product_id=product,
                count=sum(stars),
                average=_average(sum((i + 1) * n for i, n in enumerate(stars)), sum(stars)),
                distribution=stars,
            )
            for product, stars in counts.items()
        ]

    async def page(self, product_id: UUID, *, page: int, page_size: int) -> ReviewPage:
        (summary,) = await self.summaries([product_id])
        rows = await self.session.scalars(
            select(ProductReview)
            .where(ProductReview.product_id == product_id, ProductReview.is_hidden.is_(False))
            .order_by(ProductReview.created_at.desc(), ProductReview.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return ReviewPage(
            summary=summary,
            items=[_view(row) for row in rows],
            page=page,
            page_size=page_size,
            total=summary.count,
        )

    def _purchase(self, actor: Actor, product_id: UUID) -> Select[str]:
        """The product's name on the customer's latest delivered order containing it."""
        return (
            select(OrderItem.product_name)
            .join(OrderRecord, OrderRecord.id == OrderItem.order_id)
            .where(
                OrderRecord.customer_id == actor.user_id,
                OrderRecord.status == OrderStatus.COMPLETED,
                OrderItem.product_id == product_id,
            )
            .order_by(OrderRecord.created_at.desc())
            .limit(1)
        )

    def _own(self, actor: Actor, product_id: UUID) -> Select[ProductReview]:
        return select(ProductReview).where(
            ProductReview.product_id == product_id, ProductReview.customer_id == actor.user_id
        )

    async def mine(self, actor: Actor, product_id: UUID) -> MyReview:
        bought = await self.session.scalar(self._purchase(actor, product_id))
        row = await self.session.scalar(self._own(actor, product_id))
        return MyReview(
            can_review=bought is not None,
            review=_view(row) if row is not None else None,
            hidden=row.is_hidden if row is not None else False,
        )

    async def write(self, actor: Actor, product_id: UUID, body: ReviewInput) -> MyReview:
        """Creates or replaces the customer's review. A hidden review stays hidden."""
        async with self.session.begin():
            product_name = await self.session.scalar(self._purchase(actor, product_id))
            if product_name is None:
                raise _not_allowed()
            values = {
                "author_name": display_name(actor.full_name),
                "rating": body.rating,
                "comment": body.comment,
            }
            statement = (
                insert(ProductReview)
                .values(
                    product_id=product_id,
                    customer_id=actor.user_id,
                    product_name=product_name,
                    **values,
                )
                .on_conflict_do_update(
                    constraint="uq_product_reviews_product_id",
                    set_={**values, "updated_at": func.now()},
                )
            )
            await self.session.execute(statement)
        row = await self.session.scalar(
            self._own(actor, product_id).execution_options(populate_existing=True)
        )
        assert row is not None
        return MyReview(can_review=True, review=_view(row), hidden=row.is_hidden)

    async def delete(self, actor: Actor, product_id: UUID) -> None:
        async with self.session.begin():
            row = await self.session.scalar(self._own(actor, product_id))
            if row is None:
                raise ServiceError(404, "NOT_FOUND", "Review not found")
            await self.session.delete(row)

    async def admin_page(
        self, *, page: int, page_size: int, hidden: bool | None, product_id: UUID | None
    ) -> AdminReviewPage:
        query = select(ProductReview)
        if hidden is not None:
            query = query.where(ProductReview.is_hidden.is_(hidden))
        if product_id is not None:
            query = query.where(ProductReview.product_id == product_id)
        total = await self.session.scalar(select(func.count()).select_from(query.subquery()))
        rows = await self.session.scalars(
            query.order_by(ProductReview.created_at.desc(), ProductReview.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return AdminReviewPage(
            items=[_admin_view(row) for row in rows],
            page=page,
            page_size=page_size,
            total=total or 0,
        )

    async def moderate(self, review_id: UUID, *, hidden: bool) -> AdminReview:
        async with self.session.begin():
            row = await self.session.get(ProductReview, review_id, with_for_update=True)
            if row is None:
                raise ServiceError(404, "NOT_FOUND", "Review not found")
            row.is_hidden = hidden
        await self.session.refresh(row)
        return _admin_view(row)
