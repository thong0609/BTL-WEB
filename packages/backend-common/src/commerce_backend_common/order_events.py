"""Events Order publishes on commerce.events (docs/contracts/MESSAGES.md, section 4A).

Order owns this contract; subscribers (notification-service) parse it with the same model.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints

from commerce_backend_common.schemas import ApiModel

ORDER_STATUS_CHANGED = "OrderStatusChanged"
ORDER_STATUS_CHANGED_ROUTE = "order.status-changed"

OrderStatusName = Literal[
    "PROCESSING",
    "AWAITING_CONFIRMATION",
    "PREPARING",
    "SHIPPING",
    "COMPLETED",
    "CANCELLING",
    "CANCELLED",
    "REJECTED",
]
# The language the customer used when ordering: the web's two languages.
CustomerLocale = Literal["vi", "en"]


class OrderStatusChanged(ApiModel):
    """One status transition of one order, written to the outbox with the transition."""

    # Version 1 consumers ignore fields added later (MESSAGES.md section 5).
    model_config = ConfigDict(extra="ignore")

    order_id: UUID
    order_number: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    customer_id: UUID
    # NULL for orders placed before Order recorded it.
    customer_email: Annotated[str, StringConstraints(min_length=3, max_length=320)] | None
    from_status: OrderStatusName | None
    to_status: OrderStatusName
    reason: Annotated[str, Field(max_length=1000)] | None
    total_amount: Annotated[str, StringConstraints(pattern=r"^[0-9]{1,19}$")]
    currency: Literal["VND"]
    payment_method: Literal["COD", "SIMULATED", "PAYOS"]
    # Added after version 1: events without it are older orders, all in Vietnamese.
    locale: CustomerLocale = "vi"
