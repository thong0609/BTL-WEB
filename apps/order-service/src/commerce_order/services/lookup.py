"""Order lookup without signing in (DEC-32).

The order number (32 hex characters, from a random UUID) and the delivery phone must both match.
A wrong pair answers like an unknown order. Failed tries are counted per order number, so a
known number cannot be paired with phone after phone: after LOOKUP_FAILURES_MAX failures the
number is refused, even with the right phone, until the window ends.
"""

import hashlib
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import TrackedItem, TrackedOrder, TrackedStep
from commerce_order.models import OrderItem, OrderRecord, OrderStatusHistory
from commerce_order.services.reviews import display_name

LOOKUP_FAILURES_MAX: Final = 5
LOOKUP_WINDOW_SECONDS: Final = 15 * 60
LOOKUP_KEYS_MAX: Final = 10_000
_NOT_NUMBER = re.compile(r"[\s#-]")


def normalize_number(value: str) -> str:
    """As printed or pasted: case, spaces, dashes and a leading '#' do not matter."""
    return _NOT_NUMBER.sub("", value).upper()


def normalize_phone(value: str) -> str:
    """Digits only, with +84 / 84 written as the leading 0 of a Vietnamese number."""
    digits = re.sub(r"\D", "", value)
    if value.strip().startswith("+84") or (digits.startswith("84") and len(digits) == 11):
        digits = "0" + digits[2:]
    return digits


class LookupLimiter:
    """Failed tries per order number in a fixed window, in this process, bounded in memory."""

    def __init__(
        self,
        limit: int = LOOKUP_FAILURES_MAX,
        window_seconds: int = LOOKUP_WINDOW_SECONDS,
        max_keys: int = LOOKUP_KEYS_MAX,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self.clock = clock
        self._failures: OrderedDict[str, tuple[float, int]] = OrderedDict()

    @staticmethod
    def _key(number: str) -> str:
        return hashlib.sha256(number.encode()).hexdigest()

    def _current(self, key: str) -> tuple[float, int] | None:
        entry = self._failures.get(key)
        if entry is not None and self.clock() - entry[0] >= self.window:
            del self._failures[key]
            return None
        return entry

    def check(self, number: str) -> None:
        entry = self._current(self._key(number))
        if entry is not None and entry[1] >= self.limit:
            retry = max(1, int(entry[0] + self.window - self.clock()))
            raise ServiceError(
                429,
                "RATE_LIMITED",
                "Too many lookups for this order",
                details={"retryAfterSeconds": retry},
            )

    def failed(self, number: str) -> None:
        key = self._key(number)
        entry = self._current(key)
        started, count = entry if entry is not None else (self.clock(), 0)
        self._failures[key] = (started, count + 1)
        self._failures.move_to_end(key)
        while len(self._failures) > self.max_keys:
            self._failures.popitem(last=False)


def _not_found() -> ServiceError:
    return ServiceError(404, "NOT_FOUND", "No order matches this number and phone")


async def lookup_order(
    session: AsyncSession, limiter: LookupLimiter, order_number: str, phone: str
) -> TrackedOrder:
    number = normalize_number(order_number)
    limiter.check(number)
    async with session.begin():
        row = await session.scalar(select(OrderRecord).where(OrderRecord.order_number == number))
        if row is None or normalize_phone(row.recipient_phone) != normalize_phone(phone):
            limiter.failed(number)
            raise _not_found()
        items = (
            await session.scalars(
                select(OrderItem).where(OrderItem.order_id == row.id).order_by(OrderItem.id)
            )
        ).all()
        steps = (
            await session.scalars(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id == row.id)
                .order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
            )
        ).all()
        return TrackedOrder(
            order_number=row.order_number,
            status=row.status,
            payment_method=row.payment_method,
            payment_status=row.payment_status,
            recipient_name=display_name(row.recipient_name),
            items=[
                TrackedItem(
                    name=item.product_name,
                    quantity=item.quantity,
                    line_total_amount=item.line_total_amount,
                )
                for item in items
            ],
            subtotal_amount=row.subtotal_amount,
            shipping_fee_amount=row.shipping_fee_amount,
            discount_amount=row.discount_amount,
            total_amount=row.total_amount,
            currency="VND",
            created_at=row.created_at,
            history=[TrackedStep(to_status=s.to_status, created_at=s.created_at) for s in steps],
        )
