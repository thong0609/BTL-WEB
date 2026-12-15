"""Checking a code against an order, and the admin's list, create and edit of codes.

A use is an order that recorded the coupon and was not cancelled or rejected. Counting
orders instead of keeping a counter means a cancelled order gives its use back with no
extra step in the workflow. Placing an order locks the coupon row, so two checkouts
cannot both take the last use.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import Coupon as CouponOut
from commerce_order.api.schemas import CouponInput, CouponPatch, Quote, check_coupon_fields
from commerce_order.domain.coupons import DiscountRule, discount_for
from commerce_order.domain.enums import OrderStatus
from commerce_order.domain.money import calculate_totals
from commerce_order.models import Coupon, OrderRecord

# Orders that no longer hold a use of their coupon.
RELEASED = (OrderStatus.CANCELLED, OrderStatus.REJECTED)


class CouponRejected(Exception):
    """The code cannot be used for this order; code is the public error code."""

    def __init__(self, code: str, details: dict[str, Any] | None = None) -> None:
        self.code = code
        self.details = details
        super().__init__(code)

    def to_error(self) -> ServiceError:
        messages = {
            "COUPON_INVALID": "This coupon code does not exist or is not active",
            "COUPON_EXPIRED": "This coupon code has expired",
            "COUPON_MIN_SUBTOTAL": "The order is below this coupon's minimum",
            "COUPON_USED_UP": "This coupon code has no uses left",
            "COUPON_LIMIT_REACHED": "You have already used this coupon code",
        }
        return ServiceError(409, self.code, messages[self.code], details=self.details)


@dataclass(frozen=True)
class AppliedCoupon:
    coupon_id: UUID
    code: str
    discount_amount: int


def _active_uses(coupon_id: Any) -> Any:
    return (
        select(func.count())
        .select_from(OrderRecord)
        .where(OrderRecord.coupon_id == coupon_id, OrderRecord.status.not_in(RELEASED))
    )


async def apply_coupon(
    session: AsyncSession, code: str, customer_id: UUID, subtotal_amount: int, *, lock: bool
) -> AppliedCoupon:
    """lock=True only inside the transaction that writes the order."""
    query = select(Coupon).where(Coupon.code == code)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    coupon = await session.scalar(query)
    if coupon is None or not coupon.is_active:
        raise CouponRejected("COUPON_INVALID")
    # The database clock: the same one that stamps orders, whatever the app host's clock says.
    now = await _database_now(session)
    if now < coupon.starts_at:
        raise CouponRejected("COUPON_INVALID")
    if coupon.ends_at is not None and now >= coupon.ends_at:
        raise CouponRejected("COUPON_EXPIRED")
    if subtotal_amount < coupon.min_subtotal_amount:
        raise CouponRejected(
            "COUPON_MIN_SUBTOTAL", {"minSubtotalAmount": str(coupon.min_subtotal_amount)}
        )
    if coupon.usage_limit is not None:
        if (await session.scalar(_active_uses(coupon.id)) or 0) >= coupon.usage_limit:
            raise CouponRejected("COUPON_USED_UP")
    if coupon.per_customer_limit is not None:
        mine = _active_uses(coupon.id).where(OrderRecord.customer_id == customer_id)
        if (await session.scalar(mine) or 0) >= coupon.per_customer_limit:
            raise CouponRejected("COUPON_LIMIT_REACHED")
    rule = DiscountRule(coupon.percent_off, coupon.amount_off, coupon.max_discount_amount)
    return AppliedCoupon(coupon.id, coupon.code, discount_for(rule, subtotal_amount))


async def _database_now(session: AsyncSession) -> datetime:
    return (await session.execute(select(func.now()))).scalar_one()


def with_discount(quote: Quote, applied: AppliedCoupon | None) -> Quote:
    discount = applied.discount_amount if applied is not None else 0
    totals = calculate_totals(
        ((item.unit_price_amount, item.quantity) for item in quote.items),
        quote.shipping_fee_amount,
        discount,
    )
    return Quote.model_validate(
        {
            **quote.model_dump(by_alias=False),
            "discount_amount": discount,
            "coupon_code": applied.code if applied is not None else None,
            "total_amount": totals.total_amount,
        }
    )


def _view(coupon: Coupon, used: int) -> CouponOut:
    return CouponOut(
        id=coupon.id,
        code=coupon.code,
        description=coupon.description,
        percent_off=coupon.percent_off,
        amount_off=coupon.amount_off,
        max_discount_amount=coupon.max_discount_amount,
        min_subtotal_amount=coupon.min_subtotal_amount,
        starts_at=coupon.starts_at,
        ends_at=coupon.ends_at,
        usage_limit=coupon.usage_limit,
        per_customer_limit=coupon.per_customer_limit,
        is_active=coupon.is_active,
        used_count=used,
        version=coupon.version,
        created_at=coupon.created_at,
    )


class CouponAdmin:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _used(self, coupon_id: UUID) -> int:
        return await self.session.scalar(_active_uses(coupon_id)) or 0

    async def list(self) -> list[CouponOut]:
        async with self.session.begin():
            uses = (
                select(OrderRecord.coupon_id, func.count().label("used"))
                .where(OrderRecord.coupon_id.is_not(None), OrderRecord.status.not_in(RELEASED))
                .group_by(OrderRecord.coupon_id)
                .subquery()
            )
            rows = await self.session.execute(
                select(Coupon, func.coalesce(uses.c.used, 0))
                .outerjoin(uses, uses.c.coupon_id == Coupon.id)
                .order_by(Coupon.created_at.desc(), Coupon.id)
                .limit(500)
            )
            return [_view(coupon, used) for coupon, used in rows.tuples()]

    async def create(self, body: CouponInput) -> CouponOut:
        coupon = Coupon(
            code=body.code,
            description=body.description or None,
            percent_off=body.percent_off,
            amount_off=body.amount_off,
            max_discount_amount=body.max_discount_amount,
            min_subtotal_amount=body.min_subtotal_amount,
            ends_at=body.ends_at,
            usage_limit=body.usage_limit,
            per_customer_limit=body.per_customer_limit,
            is_active=body.is_active,
        )
        if body.starts_at is not None:
            coupon.starts_at = body.starts_at
        try:
            async with self.session.begin():
                if body.starts_at is None and body.ends_at is not None:
                    if body.ends_at <= await _database_now(self.session):
                        raise ServiceError(400, "VALIDATION_ERROR", "endsAt must be in the future")
                self.session.add(coupon)
                await self.session.flush()
                await self.session.refresh(coupon)
                return _view(coupon, 0)
        except IntegrityError as exc:
            if "uq_coupons_code" in str(exc.orig):
                raise ServiceError(409, "CONFLICT", "This coupon code already exists") from exc
            raise

    async def update(self, coupon_id: UUID, body: CouponPatch) -> CouponOut:
        async with self.session.begin():
            coupon = await self.session.scalar(
                select(Coupon)
                .where(Coupon.id == coupon_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if coupon is None:
                raise ServiceError(404, "NOT_FOUND", "Resource not found")
            if coupon.version != body.expected_version:
                raise ServiceError(
                    409, "CONFLICT", "Coupon version conflict; reload it before saving"
                )
            changed = body.model_fields_set - {"expected_version"}
            values = {name: getattr(body, name) for name in changed}
            if "percent_off" in values and coupon.percent_off is None:
                raise ServiceError(
                    400, "VALIDATION_ERROR", "This coupon takes an amount off, not a percentage"
                )
            if "amount_off" in values and coupon.amount_off is None:
                raise ServiceError(
                    400, "VALIDATION_ERROR", "This coupon takes a percentage off, not an amount"
                )
            merged = {
                name: values.get(name, getattr(coupon, name))
                for name in (
                    "percent_off",
                    "amount_off",
                    "max_discount_amount",
                    "starts_at",
                    "ends_at",
                )
            }
            try:
                check_coupon_fields(**merged)
            except ValueError as exc:
                raise ServiceError(400, "VALIDATION_ERROR", str(exc)) from exc
            if "description" in values:
                values["description"] = values["description"] or None
            for name, value in values.items():
                setattr(coupon, name, value)
            coupon.version += 1
            await self.session.flush()
            await self.session.refresh(coupon)
            return _view(coupon, await self._used(coupon.id))
