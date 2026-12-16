"""Revenue report for the admin: COMPLETED orders, counted on the Vietnam day they completed.

Revenue is what customers paid for completed orders (``total_amount``: goods − discount +
shipping). Best sellers count goods only (``line_total_amount``, before the order's discount,
which is not split between lines). Vietnam has no daylight saving: a day is UTC+7.
"""

from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any, Final
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import (
    BestSellers,
    BoughtTogether,
    ReportGroup,
    RevenuePoint,
    RevenueReport,
    RevenueTotals,
    TopProduct,
)
from commerce_order.domain.enums import OrderStatus
from commerce_order.domain.transitions import Actor
from commerce_order.models import OrderItem
from commerce_order.models import OrderRecord as Order
from commerce_order.services.queries import require_role

TIME_ZONE: Final = "Asia/Ho_Chi_Minh"
VIETNAM: Final = timezone(timedelta(hours=7))
MAX_DAYS: Final = 366
MAX_MONTHS: Final = 36
TOP_LIMIT: Final = 10
EARLIEST: Final = date(2000, 1, 1)
LATEST: Final = date(2100, 12, 31)


def _months(start: date, end: date) -> list[date]:
    months, month = [], start.replace(day=1)
    while month <= end:
        months.append(month)
        month = (month + timedelta(days=32)).replace(day=1)
    return months


def periods(start: date, end: date, group: ReportGroup) -> list[str]:
    """Every day (or month) of the range, so a day without orders still shows as zero."""
    if group == "MONTH":
        return [month.strftime("%Y-%m") for month in _months(start, end)]
    return [(start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]


def check_range(start: date, end: date, group: ReportGroup) -> None:
    if not (EARLIEST <= start <= LATEST and EARLIEST <= end <= LATEST):
        raise ServiceError(400, "VALIDATION_ERROR", "Dates must be between 2000 and 2100")
    if end < start:
        raise ServiceError(400, "VALIDATION_ERROR", "'to' must not be before 'from'")
    if group == "DAY" and (end - start).days + 1 > MAX_DAYS:
        raise ServiceError(400, "VALIDATION_ERROR", f"At most {MAX_DAYS} days by day")
    if group == "MONTH" and len(_months(start, end)) > MAX_MONTHS:
        raise ServiceError(400, "VALIDATION_ERROR", f"At most {MAX_MONTHS} months by month")


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """From the start of ``start`` to the start of the day after ``end``, Vietnam time, in UTC."""
    first = datetime.combine(start, time.min, VIETNAM).astimezone(UTC)
    after = datetime.combine(end + timedelta(days=1), time.min, VIETNAM).astimezone(UTC)
    return first, after


BEST_SELLER_DAYS: Final = 30
BEST_SELLER_LIMIT: Final = 12
TOGETHER_DAYS: Final = 180
TOGETHER_LIMIT: Final = 8
TOGETHER_MIN_ORDERS: Final = 2


class RevenueReports:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def best_sellers(self, limit: int) -> BestSellers:
        """For the home page: the products sold most in the last 30 days, without the figures."""
        since = func.now() - timedelta(days=BEST_SELLER_DAYS)
        quantity = func.sum(OrderItem.quantity)
        query = (
            select(OrderItem.product_id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.status == OrderStatus.COMPLETED, Order.completed_at >= since)
            .group_by(OrderItem.product_id)
            .order_by(
                quantity.desc(), func.count(func.distinct(Order.id)).desc(), OrderItem.product_id
            )
            .limit(limit)
        )
        async with self.session.begin():
            ids = list((await self.session.scalars(query)).all())
        return BestSellers(days=BEST_SELLER_DAYS, product_ids=ids)

    async def bought_together(self, product_id: UUID, limit: int) -> BoughtTogether:
        """Products in the same completed orders as this one in the last 180 days.

        A product counts only when at least two orders had both, so one customer's basket is
        never told to everyone.
        """
        since = func.now() - timedelta(days=TOGETHER_DAYS)
        mine = aliased(OrderItem)
        other = aliased(OrderItem)
        orders = func.count(func.distinct(Order.id))
        query = (
            select(other.product_id)
            .select_from(mine)
            .join(Order, Order.id == mine.order_id)
            .join(
                other,
                and_(other.order_id == mine.order_id, other.product_id != mine.product_id),
            )
            .where(
                mine.product_id == product_id,
                Order.status == OrderStatus.COMPLETED,
                Order.completed_at >= since,
            )
            .group_by(other.product_id)
            .having(orders >= TOGETHER_MIN_ORDERS)
            .order_by(orders.desc(), func.sum(other.quantity).desc(), other.product_id)
            .limit(limit)
        )
        async with self.session.begin():
            ids = list((await self.session.scalars(query)).all())
        return BoughtTogether(days=TOGETHER_DAYS, product_ids=ids)

    async def revenue(
        self, actor: Actor, start: date, end: date, group: ReportGroup
    ) -> RevenueReport:
        require_role(actor, admin=True)
        check_range(start, end, group)
        first, after = _bounds(start, end)
        completed = (
            Order.status == OrderStatus.COMPLETED,
            Order.completed_at >= first,
            Order.completed_at < after,
        )
        local = func.timezone(TIME_ZONE, Order.completed_at)
        bucket = func.to_char(local, "YYYY-MM" if group == "MONTH" else "YYYY-MM-DD")
        by_period = (
            select(bucket, func.count(), func.coalesce(func.sum(Order.total_amount), 0))
            .where(*completed)
            .group_by(bucket)
        )
        sums = select(
            func.count(),
            func.coalesce(func.sum(Order.total_amount), 0),
            func.coalesce(func.sum(Order.subtotal_amount), 0),
            func.coalesce(func.sum(Order.discount_amount), 0),
            func.coalesce(func.sum(Order.shipping_fee_amount), 0),
        ).where(*completed)
        sold = (
            select(func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .where(*completed)
        )
        quantity = func.sum(OrderItem.quantity)
        goods = func.sum(OrderItem.line_total_amount)
        # The name and SKU of the latest completed order: a product renamed since shows today's.
        latest = Order.completed_at.desc()
        top = (
            select(
                OrderItem.product_id,
                func.array_agg(aggregate_order_by(OrderItem.product_name, latest))[1],
                func.array_agg(aggregate_order_by(OrderItem.product_sku, latest))[1],
                quantity,
                goods,
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(*completed)
            .group_by(OrderItem.product_id)
            .order_by(quantity.desc(), goods.desc(), OrderItem.product_id)
            .limit(TOP_LIMIT)
        )
        async with self.session.begin():
            # One snapshot, so the totals, the series and the best sellers agree.
            await self.session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            rows: list[Any] = list((await self.session.execute(by_period)).all())
            counted = {period: (int(count), int(amount)) for period, count, amount in rows}
            count, revenue, subtotal, discount, shipping = (await self.session.execute(sums)).one()
            items_sold = await self.session.scalar(sold)
            best: list[Any] = list((await self.session.execute(top)).all())
        orders = int(count)
        return RevenueReport(
            from_date=start.isoformat(),
            to_date=end.isoformat(),
            group_by=group,
            time_zone=TIME_ZONE,
            totals=RevenueTotals(
                order_count=orders,
                revenue_amount=int(revenue),
                subtotal_amount=int(subtotal),
                discount_amount=int(discount),
                shipping_fee_amount=int(shipping),
                items_sold=int(items_sold or 0),
                average_order_amount=int(revenue) // orders if orders else 0,
            ),
            series=[
                RevenuePoint(
                    period=period,
                    order_count=counted.get(period, (0, 0))[0],
                    revenue_amount=counted.get(period, (0, 0))[1],
                )
                for period in periods(start, end, group)
            ],
            top_products=[
                TopProduct(
                    product_id=product_id,
                    product_name=name,
                    product_sku=sku,
                    quantity=int(sold_quantity),
                    revenue_amount=int(amount),
                )
                for product_id, name, sku, sold_quantity, amount in best
            ],
        )
