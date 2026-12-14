"""OrderStatusChanged: written to the outbox in the same transaction as the status change."""

from uuid import UUID

from commerce_backend_common.order_events import (
    ORDER_STATUS_CHANGED,
    ORDER_STATUS_CHANGED_ROUTE,
    OrderStatusChanged,
)
from commerce_order.domain.enums import OrderStatus
from commerce_order.models import OrderRecord, OutboxMessage


def status_changed(
    order: OrderRecord,
    from_status: OrderStatus | None,
    to_status: OrderStatus,
    *,
    reason: str | None,
    correlation_id: UUID,
    causation_id: UUID | None = None,
) -> OutboxMessage:
    payload = OrderStatusChanged(
        order_id=order.id,
        order_number=order.order_number,
        customer_id=order.customer_id,
        customer_email=order.customer_email,
        from_status=str(from_status) if from_status else None,
        to_status=str(to_status),
        reason=reason,
        total_amount=str(order.total_amount),
        currency="VND",
        payment_method=str(order.payment_method),
        locale="en" if order.customer_locale == "en" else "vi",
    )
    return OutboxMessage(
        message_type=ORDER_STATUS_CHANGED,
        aggregate_type="ORDER",
        aggregate_id=order.id,
        exchange_name="commerce.events",
        routing_key=ORDER_STATUS_CHANGED_ROUTE,
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload.model_dump(mode="json"),
    )
