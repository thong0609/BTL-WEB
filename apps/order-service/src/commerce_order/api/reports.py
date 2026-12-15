"""Admin reports (revenue by day or month, best sellers)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import (
    AdminActorDependency,
    SessionDependency,
    private_response,
)
from commerce_order.api.schemas import ReportGroup, RevenueReport
from commerce_order.services.reports import RevenueReports

router = APIRouter(
    prefix="/api/v1/admin/reports", tags=["Admin"], dependencies=[Depends(private_response)]
)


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
