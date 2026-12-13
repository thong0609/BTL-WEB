"""Payment-owned HTTP routes from docs/contracts/HTTP-API.md."""

import json
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_payment.db import session_dependency
from commerce_payment.models import (
    DemoConfiguration,
    DemoConfigurationHistory,
    PaymentAttempt,
    RefundAttempt,
)
from commerce_payment.handling import apply_payos_webhook
from commerce_payment.payos import PayOsError, verify_webhook_data
from commerce_payment.security import CurrentUser, DemoAdmin, InternalCaller
from commerce_payment.settings import Settings
from commerce_payment.views import (
    DemoScenario,
    PayOsCheckoutView,
    PaymentView,
    RefundView,
)

router = APIRouter()
SessionDep = Annotated[AsyncSession, Depends(session_dependency)]


def settings_from_app(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/api/v1/payments/{payment_id}", response_model=PaymentView)
async def get_payment(payment_id: UUID, user: CurrentUser, session: SessionDep) -> PaymentView:
    payment = await session.scalar(select(PaymentAttempt).where(PaymentAttempt.id == payment_id))
    # Owner only; a payment of another customer is reported as missing.
    if payment is None or payment.customer_id != user.id:
        raise ServiceError(404, "NOT_FOUND", "Resource not found")
    refund = await session.scalar(
        select(RefundAttempt).where(RefundAttempt.payment_id == payment.id)
    )
    return _payment_view(payment, refund)


@router.get(
    "/internal/payments/by-order/{order_id}",
    response_model=PaymentView,
    tags=["internal"],
)
async def get_payment_by_order(
    order_id: UUID, _caller: InternalCaller, session: SessionDep
) -> PaymentView:
    payment = await session.scalar(
        select(PaymentAttempt).where(PaymentAttempt.order_id == order_id)
    )
    if payment is None:
        raise ServiceError(404, "NOT_FOUND", "Resource not found")
    refund = await session.scalar(
        select(RefundAttempt).where(RefundAttempt.payment_id == payment.id)
    )
    return _payment_view(payment, refund)


@router.get("/api/v1/admin/demo/payment-scenario", response_model=DemoScenario, tags=["Admin"])
async def get_demo_scenario(_admin: DemoAdmin, session: SessionDep) -> DemoScenario:
    config = await session.get(DemoConfiguration, 1)
    if config is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Demo configuration is missing")
    return DemoScenario(
        payment_scenario=config.payment_scenario,
        refund_scenario=config.refund_scenario,
        delay_seconds=config.delay_seconds,
    )


@router.put("/api/v1/admin/demo/payment-scenario", response_model=DemoScenario, tags=["Admin"])
async def put_demo_scenario(
    body: DemoScenario, admin: DemoAdmin, session: SessionDep
) -> DemoScenario:
    async with session.begin():
        config = await session.get(DemoConfiguration, 1, with_for_update=True)
        if config is None:
            raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Demo configuration is missing")
        now = datetime.now(UTC)
        actor_id = admin.id
        config.payment_scenario = body.payment_scenario
        config.refund_scenario = body.refund_scenario
        config.delay_seconds = body.delay_seconds
        config.version += 1
        config.updated_by = actor_id
        config.updated_at = now
        session.add(
            DemoConfigurationHistory(
                id=uuid4(),
                configuration_id=config.id,
                version=config.version,
                snapshot=body.model_dump(mode="json", by_alias=True),
                actor_id=actor_id,
                created_at=now,
            )
        )
    return body


@router.post("/webhooks/payos", tags=["webhooks"])
async def payos_webhook(request: Request, settings: Annotated[Settings, Depends(settings_from_app)]) -> Response:
    if settings.payos_checksum_key is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "payOS webhook is not configured")
    raw = await request.body()
    if not raw:
        raise ServiceError(400, "VALIDATION_ERROR", "Empty request body")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ServiceError(400, "VALIDATION_ERROR", "Invalid JSON body") from exc
    if not isinstance(parsed, dict):
        raise ServiceError(400, "VALIDATION_ERROR", "Invalid JSON body")
    body = parsed
    checksum_key = settings.payos_checksum_key.get_secret_value()
    try:
        verify_webhook_data(body, checksum_key)
    except PayOsError as failure:
        if failure.code == "INVALID_SIGNATURE":
            raise ServiceError(401, "UNAUTHORIZED", "Invalid payOS signature") from failure
        raise ServiceError(400, "VALIDATION_ERROR", "Invalid payOS payload") from failure
    database = getattr(request.app.state, "database", None)
    if database is None:
        return Response(status_code=200, content="OK")
    try:
        async with database.session() as session:
            outcome = await apply_payos_webhook(session, body, settings=settings)
    except PayOsError as failure:
        if failure.code == "AMOUNT_MISMATCH":
            raise ServiceError(409, "CONFLICT", "Payment amount mismatch") from failure
        raise ServiceError(400, "VALIDATION_ERROR", "Invalid payOS payload") from failure
    if outcome == "duplicate":
        return Response(status_code=200, content="OK")
    if outcome == "ignored":
        return Response(status_code=200, content="IGNORED")
    return Response(status_code=200, content="OK")


def _payment_view(payment: PaymentAttempt, refund: RefundAttempt | None) -> PaymentView:
    refund_view = None
    if refund is not None:
        refund_view = RefundView(id=refund.id, status=refund.status, amount=refund.amount)
    payos_view = None
    if payment.method == "PAYOS" and payment.payos_checkout_url and payment.payos_order_code is not None:
        payos_view = PayOsCheckoutView(
            checkout_url=payment.payos_checkout_url,
            order_code=payment.payos_order_code,
        )
    return PaymentView(
        id=payment.id,
        order_id=payment.order_id,
        method=payment.method,
        amount=payment.amount,
        currency="VND",
        status=payment.status,
        version=payment.version,
        refund=refund_view,
        payos=payos_view,
    )
