"""Turn one OrderStatusChanged event into at most one pending email."""

from typing import Literal

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.messaging import MessageEnvelope
from commerce_backend_common.order_events import ORDER_STATUS_CHANGED, OrderStatusChanged
from commerce_notification.models import OrderNotification
from commerce_notification.templates import EMAIL_STATUSES, render

Outcome = Literal["queued", "duplicate", "ignored"]


class NotificationMessageError(ValueError):
    """The message can never be handled: it goes to the dead-letter queue."""


async def record(session: AsyncSession, envelope: MessageEnvelope, web_base_url: str) -> Outcome:
    if envelope.message_type != ORDER_STATUS_CHANGED:
        raise NotificationMessageError("UNKNOWN_TYPE")
    try:
        event = OrderStatusChanged.model_validate(envelope.payload)
    except ValidationError as exc:
        raise NotificationMessageError("INVALID_MESSAGE") from exc
    # Orders placed before Order kept the email have none: nothing to send.
    if event.to_status not in EMAIL_STATUSES or event.customer_email is None:
        return "ignored"
    email = render(event, web_base_url)
    async with session.begin():
        inserted = await session.scalar(
            insert(OrderNotification)
            .values(
                order_id=event.order_id,
                customer_id=event.customer_id,
                to_status=event.to_status,
                source_message_id=envelope.message_id,
                recipient=event.customer_email,
                subject=email.subject,
                text_body=email.text,
                html_body=email.html,
            )
            .on_conflict_do_nothing(constraint="uq_order_notifications_order_status")
            .returning(OrderNotification.id)
        )
    return "queued" if inserted is not None else "duplicate"
