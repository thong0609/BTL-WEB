import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from commerce_backend_common.database import Database
from commerce_backend_common.messaging import MessageEnvelope
from commerce_payment import handling
from commerce_payment.contracts import PaymentMessageError, parse_command
from commerce_payment.db import SPEC
from commerce_payment.handling import apply_payos_webhook, handle_message, settle_due
from commerce_payment.main import create_app
from commerce_payment.models import OutboxMessage, PaymentAttempt
from commerce_payment.payos import (
    PAYOS_EXPIRED,
    PAYOS_FAILURE,
    PayOsError,
    create_payment_link,
    sign_create_payment_link,
    sign_webhook_data,
    verify_webhook_signature,
)
from commerce_payment.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 10, 24, 12, 0, tzinfo=UTC)
CHECKSUM = "test-checksum-key-for-payos"


def _settings(**overrides):
    values = {
        "_env_file": None,
        "app_env": "test",
        "payos_mode": "stub",
        "payos_checksum_key": SecretStr(CHECKSUM),
        **overrides,
    }
    return Settings(**values)


@pytest.fixture(scope="module")
def payment_runtime_url(postgres_test):
    env = postgres_test["env"]
    password = quote(postgres_test["password"], safe="")
    port = postgres_test["port"]
    _database_command("bootstrap", "--target", "test", "--apply", env=env)
    service_env = dict(env)
    service_env.update(
        DB_SSL_MODE="disable",
        SERVICE_NAME="payment-service",
        DB_SCHEMA="commerce_payments",
        DATABASE_URL=(f"postgresql://payment_runtime:{password}@127.0.0.1:{port}/commerce_test"),
        MIGRATION_DATABASE_URL=(
            f"postgresql://payment_migrator:{password}@127.0.0.1:{port}/commerce_test"
        ),
    )
    _database_command("upgrade", "--service", "payment-service", "--apply", env=service_env)
    return f"postgresql+asyncpg://payment_runtime:{password}@127.0.0.1:{port}/commerce_test"


def _database_command(*arguments, env):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/database.py"), *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return result


def _initialize(order_id, amount="430000"):
    return MessageEnvelope(
        message_id=uuid4(),
        message_type="InitializePayOsPayment",
        version=1,
        correlation_id=uuid4(),
        causation_id=None,
        occurred_at=NOW,
        payload={
            "orderId": str(order_id),
            "operationId": str(uuid4()),
            "customerId": str(uuid4()),
            "amount": amount,
            "currency": "VND",
        },
    )


def _webhook(order_code, amount, *, success=True, code="00"):
    data = {
        "orderCode": order_code,
        "amount": amount,
        "description": "P-test",
        "reference": "REF-1",
        "paymentLinkId": "link-1",
        "code": code,
    }
    return {
        "code": code,
        "desc": "success",
        "success": success,
        "data": data,
        "signature": sign_webhook_data(data, CHECKSUM),
    }


def test_payos_webhook_signature_matches_payos_docs_sample():
    checksum_key = "1a54716c8f0efb2744fb28b6e38b25da7f67a925d98bc1c18bd8faaecadd7675"
    body = {
        "code": "00",
        "desc": "success",
        "success": True,
        "data": {
            "orderCode": 123,
            "amount": 3000,
            "description": "VQRIO123",
            "accountNumber": "12345678",
            "reference": "TF230204212323",
            "transactionDateTime": "2023-02-04 18:25:00",
            "currency": "VND",
            "paymentLinkId": "124c33293c43417ab7879e14c8d9eb18",
            "code": "00",
            "desc": "Thành công",
            "counterAccountBankId": "",
            "counterAccountBankName": "",
            "counterAccountName": "",
            "counterAccountNumber": "",
            "virtualAccountName": "",
            "virtualAccountNumber": "",
        },
        "signature": "412e915d2871504ed31be63c8f62a149a4410d34c4c42affc9006ef9917eaa03",
    }
    parsed = verify_webhook_signature(body, checksum_key)
    assert (parsed.order_code, parsed.amount) == (123, 3000)


def test_payos_create_link_signature_is_stable():
    signature = sign_create_payment_link(
        order_code=123,
        amount=3000,
        description="P123",
        return_url="https://shop.test/return",
        cancel_url="https://shop.test/cancel",
        checksum_key=CHECKSUM,
    )
    assert len(signature) == 64
    assert signature == sign_create_payment_link(
        order_code=123,
        amount=3000,
        description="P123",
        return_url="https://shop.test/return",
        cancel_url="https://shop.test/cancel",
        checksum_key=CHECKSUM,
    )


def test_payos_webhook_rejects_bad_signature():
    body = _webhook(1, 1000)
    body["signature"] = "deadbeef"
    with pytest.raises(PayOsError) as failure:
        verify_webhook_signature(body, CHECKSUM)
    assert failure.value.code == "INVALID_SIGNATURE"


def test_live_link_request_is_signed_and_returns_the_qr_text():
    seen = []

    def payos(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "code": "00",
                "data": {
                    "checkoutUrl": "https://pay.payos.vn/web/abc",
                    "paymentLinkId": "abc",
                    "qrCode": "00020101021238570010A000000727",
                },
            },
        )

    settings = _settings(
        payos_mode="live",
        payos_client_id=SecretStr("client"),
        payos_api_key=SecretStr("api-key"),
    )
    expires_at = NOW + timedelta(minutes=15)
    link = asyncio.run(
        create_payment_link(
            settings,
            order_code=1000000001,
            amount=430000,
            payment_id=uuid4(),
            expires_at=expires_at,
            transport=httpx.MockTransport(payos),
        )
    )
    assert link.qr_code == "00020101021238570010A000000727"
    assert link.checkout_url == "https://pay.payos.vn/web/abc"
    sent = json.loads(seen[0].content)
    assert seen[0].headers["x-client-id"] == "client"
    assert seen[0].headers["x-api-key"] == "api-key"
    assert sent["expiredAt"] == int(expires_at.timestamp())
    assert sent["signature"] == sign_create_payment_link(
        order_code=1000000001,
        amount=430000,
        description=sent["description"],
        return_url=sent["returnUrl"],
        cancel_url=sent["cancelUrl"],
        checksum_key=CHECKSUM,
    )


@pytest.mark.parametrize(
    ("response", "transient"),
    [
        (httpx.Response(503), True),
        (httpx.Response(429), True),
        (httpx.Response(200, text="<html>"), True),
        (httpx.Response(400), False),
        (httpx.Response(200, json={"code": "20", "desc": "bad"}), False),
    ],
)
def test_payos_failures_say_whether_a_retry_can_help(response, transient):
    settings = _settings(
        payos_mode="live",
        payos_client_id=SecretStr("client"),
        payos_api_key=SecretStr("api-key"),
    )
    with pytest.raises(PayOsError) as failure:
        asyncio.run(
            create_payment_link(
                settings,
                order_code=1000000001,
                amount=430000,
                payment_id=uuid4(),
                expires_at=NOW,
                transport=httpx.MockTransport(lambda _request: response),
            )
        )
    assert failure.value.transient is transient


def test_webhook_route_checks_the_signature_before_anything_else():
    app = create_app(_settings(database_enabled=False, broker_enabled=False))

    async def post(body):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/webhooks/payos", json=body)

    forged = _webhook(99, 1000)
    forged["data"]["amount"] = 1
    assert asyncio.run(post(forged)).status_code == 401
    # A genuine call with no database must be retried by payOS, not acknowledged.
    assert asyncio.run(post(_webhook(99, 1000))).status_code == 503


@pytest.mark.integration
def test_initialize_creates_a_pending_link(payment_runtime_url):
    async def exercise():
        order_id = uuid4()
        envelope = _initialize(order_id)
        parse_command(envelope)
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                result = await handle_message(session, envelope, now=NOW, settings=_settings())
                payment = await _payment(session, order_id)
        assert result.event_type == "PaymentInitialized"
        assert payment.method == "PAYOS" and payment.status == "PENDING"
        assert payment.payos_order_code >= 1000000000
        assert payment.payos_checkout_url.startswith("https://")
        assert payment.payos_expires_at == NOW + timedelta(seconds=900)

    asyncio.run(exercise())


@pytest.mark.integration
def test_webhook_answers_the_original_command(payment_runtime_url):
    """Order accepts PaymentSucceeded only with the command's correlation and causation ids."""

    async def exercise():
        order_id = uuid4()
        envelope = _initialize(order_id)
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                await handle_message(session, envelope, now=NOW, settings=_settings())
                payment = await _payment(session, order_id)
                body = _webhook(payment.payos_order_code, payment.amount)
                ignored = await apply_payos_webhook(
                    session,
                    _webhook(payment.payos_order_code, payment.amount, success=False),
                    checksum_key=CHECKSUM,
                    now=NOW,
                )
                outcome = await apply_payos_webhook(session, body, checksum_key=CHECKSUM, now=NOW)
                duplicate = await apply_payos_webhook(session, body, checksum_key=CHECKSUM, now=NOW)
                payment = await _payment(session, order_id)
                events = await _events(session, order_id)
        assert (ignored, outcome, duplicate) == ("ignored", "applied", "duplicate")
        assert payment.status == "SUCCEEDED" and payment.version == 2
        succeeded = [row for row in events if row.message_type == "PaymentSucceeded"]
        assert len(succeeded) == 1
        assert succeeded[0].correlation_id == envelope.correlation_id
        assert succeeded[0].causation_id == envelope.message_id
        assert succeeded[0].payload["method"] == "PAYOS"
        assert succeeded[0].payload["operationId"] == envelope.payload["operationId"]

    asyncio.run(exercise())


@pytest.mark.integration
def test_webhook_with_another_amount_changes_nothing(payment_runtime_url):
    async def exercise():
        order_id = uuid4()
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                await handle_message(session, _initialize(order_id), now=NOW, settings=_settings())
                payment = await _payment(session, order_id)
                with pytest.raises(PayOsError):
                    await apply_payos_webhook(
                        session,
                        _webhook(payment.payos_order_code, payment.amount - 1),
                        checksum_key=CHECKSUM,
                    )
                payment = await _payment(session, order_id)
        assert payment.status == "PENDING"

    asyncio.run(exercise())


@pytest.mark.integration
def test_unpaid_link_expires_after_the_grace_period(payment_runtime_url):
    async def exercise():
        order_id = uuid4()
        envelope = _initialize(order_id)
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                await handle_message(session, envelope, now=NOW, settings=_settings())
                payment = await _payment(session, order_id)
                expiry = payment.payos_expires_at
                grace = 120
                await settle_due(
                    session, now=expiry + timedelta(seconds=60), late_webhook_seconds=grace
                )
                still_pending = (await _payment(session, order_id)).status
                await settle_due(
                    session, now=expiry + timedelta(seconds=121), late_webhook_seconds=grace
                )
                payment = await _payment(session, order_id)
                late = await apply_payos_webhook(
                    session,
                    _webhook(payment.payos_order_code, payment.amount),
                    checksum_key=CHECKSUM,
                )
                events = await _events(session, order_id)
        assert still_pending == "PENDING"
        assert payment.status == "FAILED" and payment.failure_code == PAYOS_EXPIRED
        failed = [row for row in events if row.message_type == "PaymentFailed"]
        assert len(failed) == 1 and failed[0].payload["code"] == PAYOS_EXPIRED
        assert failed[0].correlation_id == envelope.correlation_id
        assert failed[0].causation_id == envelope.message_id
        # Money arriving after the order was cancelled is not recorded as a payment.
        assert late == "ignored"

    asyncio.run(exercise())


@pytest.mark.integration
def test_payos_outage_is_retried_but_a_refusal_fails_the_payment(payment_runtime_url, monkeypatch):
    async def refuse(code, status):
        async def create(*_args, **_kwargs):
            raise PayOsError(code, status=status)

        monkeypatch.setattr(handling, "create_payment_link", create)

    async def exercise():
        down, refused = uuid4(), uuid4()
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                await refuse("PAYOS_UNAVAILABLE", None)
                with pytest.raises(PaymentMessageError) as failure:
                    await handle_message(session, _initialize(down), now=NOW, settings=_settings())
                assert failure.value.code == "PAYOS_UNAVAILABLE"
                assert await _payment(session, down, required=False) is None
                await refuse("PAYOS_REJECTED", 400)
                result = await handle_message(
                    session, _initialize(refused), now=NOW, settings=_settings()
                )
                payment = await _payment(session, refused)
        assert result.event_type == "PaymentFailed"
        assert payment.status == "FAILED" and payment.failure_code == PAYOS_FAILURE

    asyncio.run(exercise())


async def _payment(session, order_id, *, required=True):
    async with session.begin():
        payment = await session.scalar(
            select(PaymentAttempt).where(PaymentAttempt.order_id == order_id)
        )
    assert payment is not None or not required
    return payment


async def _events(session, order_id):
    async with session.begin():
        return (
            await session.scalars(
                select(OutboxMessage).where(
                    OutboxMessage.payload["orderId"].as_string() == str(order_id)
                )
            )
        ).all()


class _database:
    def __init__(self, url: str):
        self.url = url
        self.database = None

    async def __aenter__(self):
        self.database = Database(
            _settings(database_enabled=True, db_ssl_mode="disable", database_url=self.url),
            SPEC,
        )
        return self.database

    async def __aexit__(self, *_args):
        if self.database is not None:
            await self.database.close()
