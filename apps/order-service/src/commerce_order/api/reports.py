"""Admin reports (revenue by day or month, best sellers)."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import (
    AdminActorDependency,
    SessionDependency,
    private_response,
)
from commerce_order.api.schemas import BestSellers, BoughtTogether, ReportGroup, RevenueReport
from commerce_order.services.reports import BEST_SELLER_LIMIT, TOGETHER_LIMIT, RevenueReports

router = APIRouter(
    prefix="/api/v1/admin/reports", tags=["Admin"], dependencies=[Depends(private_response)]
)


public_router = APIRouter(prefix="/api/v1", tags=["Reports"])


@public_router.get("/best-sellers", response_model=BestSellers)
async def best_sellers(
    session: SessionDependency,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=BEST_SELLER_LIMIT)] = 8,
) -> BestSellers:
    """Public, for the home page: ids in order, no quantities or money."""
    try:
        result = await RevenueReports(session).best_sellers(limit)
    except DBAPIError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable") from exc
    response.headers["Cache-Control"] = "public, max-age=300"
    return result


@public_router.get("/products/{id}/bought-together", response_model=BoughtTogether)
async def bought_together(
    id: UUID,
    session: SessionDependency,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=TOGETHER_LIMIT)] = 4,
) -> BoughtTogether:
    """Public, for the product page: ids in order, no counts (DEC-30)."""
    try:
        result = await RevenueReports(session).bought_together(id, limit)
    except DBAPIError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable") from exc
    response.headers["Cache-Control"] = "public, max-age=300"
    return result


@router.get("/revenue", response_model=RevenueReport)
async def revenue_report(
    actor: AdminActorDependency,
    session: SessionDependency,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    group_by: Annotated[ReportGroup, Query(alias="groupBy")] = "DAY",
) -> RevenueReport:
    try:
        return await RevenueReports(session).revenue(actor, start, end, group_by)
    except DBAPIError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable") from exc
