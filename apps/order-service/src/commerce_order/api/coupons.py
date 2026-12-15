from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import (
    AdminActorDependency,
    SessionDependency,
    private_response,
)
from commerce_order.api.schemas import Coupon, CouponInput, CouponList, CouponPatch
from commerce_order.services.coupons import CouponAdmin

router = APIRouter(
    prefix="/api/v1/admin/coupons", tags=["Admin"], dependencies=[Depends(private_response)]
)


def _unavailable(exc: DBAPIError) -> ServiceError:
    return ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable")


@router.get("", response_model=CouponList)
async def list_coupons(actor: AdminActorDependency, session: SessionDependency) -> CouponList:
    try:
        return CouponList(items=await CouponAdmin(session).list())
    except DBAPIError as exc:
        raise _unavailable(exc) from exc


@router.post("", response_model=Coupon, status_code=201)
async def create_coupon(
    body: CouponInput, actor: AdminActorDependency, session: SessionDependency
) -> Coupon:
    try:
        return await CouponAdmin(session).create(body)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc


@router.patch("/{id}", response_model=Coupon)
async def update_coupon(
    id: UUID, body: CouponPatch, actor: AdminActorDependency, session: SessionDependency
) -> Coupon:
    try:
        return await CouponAdmin(session).update(id, body)
    except DBAPIError as exc:
        raise _unavailable(exc) from exc
