"""Order lookup without signing in (DEC-32)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import SessionDependency, private_response
from commerce_order.api.schemas import OrderLookupInput, TrackedOrder
from commerce_order.services.lookup import LookupLimiter, lookup_order

router = APIRouter(prefix="/api/v1", tags=["orders"], dependencies=[Depends(private_response)])


@router.post("/order-lookup", response_model=TrackedOrder)
async def find_order(
    body: OrderLookupInput, request: Request, session: SessionDependency
) -> TrackedOrder:
    """POST so the number and phone stay out of URLs and logs."""
    limiter: LookupLimiter = request.app.state.lookup_limiter
    try:
        return await lookup_order(session, limiter, body.order_number, body.phone)
    except DBAPIError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable") from exc
