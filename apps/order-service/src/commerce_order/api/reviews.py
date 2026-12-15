"""Product review routes (DEC-25): public reads, the customer's own review, admin moderation."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import (
    AdminActorDependency,
    CustomerActorDependency,
    SessionDependency,
    private_response,
)
from commerce_order.api.schemas import (
    AdminReview,
    AdminReviewPage,
    MyReview,
    RatingSummaries,
    ReviewInput,
    ReviewModeration,
    ReviewPage,
)
from commerce_order.services.reviews import MAX_SUMMARY_PRODUCTS, ReviewStore

public_router = APIRouter(prefix="/api/v1", tags=["Reviews"])
customer_router = APIRouter(
    prefix="/api/v1/products/{product_id}/reviews/mine",
    tags=["Reviews"],
    dependencies=[Depends(private_response)],
)
admin_router = APIRouter(
    prefix="/api/v1/admin/reviews", tags=["Admin"], dependencies=[Depends(private_response)]
)


def _unavailable(exc: DBAPIError) -> ServiceError:
    return ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable")


def _public(response: Response) -> None:
    # Anyone may read reviews; a minute of caching is fine for a shop page.
    response.headers["Cache-Control"] = "public, max-age=60"


@public_router.get("/products/{product_id}/reviews", response_model=ReviewPage)
async def product_reviews(
    product_id: UUID,
    session: SessionDependency,
    response: Response,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=50)] = 10,
) -> ReviewPage:
    try:
        result = await ReviewStore(session).page(product_id, page=page, page_size=page_size)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc
    _public(response)
    return result


@public_router.get("/reviews/summary", response_model=RatingSummaries)
async def rating_summaries(
    session: SessionDependency,
    response: Response,
    product_ids: Annotated[
        list[UUID], Query(alias="productId", min_length=1, max_length=MAX_SUMMARY_PRODUCTS)
    ],
) -> RatingSummaries:
    try:
        result = RatingSummaries(items=await ReviewStore(session).summaries(product_ids))
    except DBAPIError as exc:
        raise _unavailable(exc) from exc
    _public(response)
    return result


@customer_router.get("", response_model=MyReview)
async def my_review(
    product_id: UUID, actor: CustomerActorDependency, session: SessionDependency
) -> MyReview:
    try:
        return await ReviewStore(session).mine(actor, product_id)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc


@customer_router.put("", response_model=MyReview)
async def write_review(
    product_id: UUID,
    body: ReviewInput,
    actor: CustomerActorDependency,
    session: SessionDependency,
) -> MyReview:
    try:
        return await ReviewStore(session).write(actor, product_id, body)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc


@customer_router.delete("", status_code=204)
async def delete_review(
    product_id: UUID, actor: CustomerActorDependency, session: SessionDependency
) -> Response:
    try:
        await ReviewStore(session).delete(actor, product_id)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@admin_router.get("", response_model=AdminReviewPage)
async def admin_reviews(
    actor: AdminActorDependency,
    session: SessionDependency,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 20,
    hidden: bool | None = None,
    product_id: Annotated[UUID | None, Query(alias="productId")] = None,
) -> AdminReviewPage:
    try:
        return await ReviewStore(session).admin_page(
            page=page, page_size=page_size, hidden=hidden, product_id=product_id
        )
    except DBAPIError as exc:
        raise _unavailable(exc) from exc


@admin_router.patch("/{review_id}", response_model=AdminReview)
async def moderate_review(
    review_id: UUID,
    body: ReviewModeration,
    actor: AdminActorDependency,
    session: SessionDependency,
) -> AdminReview:
    try:
        return await ReviewStore(session).moderate(review_id, hidden=body.is_hidden)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc
