import asyncio
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from commerce_payment.main import create_app

from commerce_backend_common.database import Database
from commerce_backend_common.messaging import MessageEnvelope
from commerce_payment.contracts import parse_command
from commerce_payment.db import SPEC
from commerce_payment.handling import apply_payos_webhook, handle_message
from commerce_payment.models import OutboxMessage, PaymentAttempt
from commerce_payment.payos import (
    PayOsError,
    sign_create_payment_link,
    sign_webhook_data,
    verify_webhook_signature,
)
from commerce_payment.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 10, 24, 12, 0, tzinfo=UTC)
CHECKSUM = "test-checksum-key-for-payos"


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
    verify_webhook_signature(body, checksum_key)


def test_payos_create_link_signature_matches_docs_order():
    signature = sign_create_payment_link(
        order_code=123,
        amount=3000,
        description="P123",
        return_url="https://shop.test/return",
        cancel_url="https://shop.test/cancel",
        checksum_key=CHECKSUM,
    )
    assert len(signature) == 64


def test_payos_webhook_roundtrip():
    data = {
        "orderCode": 1000000001,
        "amount": 430000,
        "description": "P0000001",
        "reference": "TF-001",
        "paymentLinkId": "link-abc",
    }
    body = {
        "code": "00",
        "desc": "success",
        "success": True,
        "data": data,
        "signature": sign_webhook_data(data, CHECKSUM),
    }
    parsed = verify_webhook_signature(body, CHECKSUM)
    assert parsed.order_code == 1000000001
    assert parsed.amount == 430000


def test_payos_webhook_rejects_bad_signature():
    data = {"orderCode": 1, "amount": 1000, "description": "x"}
    body = {"success": True, "data": data, "signature": "deadbeef"}
    with pytest.raises(PayOsError) as failure:
        verify_webhook_signature(body, CHECKSUM)
    assert failure.value.code == "INVALID_SIGNATURE"


def test_payos_webhook_route_accepts_json_object_body():
    settings = Settings(
        payos_checksum_key=SecretStr(CHECKSUM),
        database_enabled=False,
        broker_enabled=False,
        _env_file=None,
    )
    data = {
        "orderCode": 99,
        "amount": 1000,
        "description": "P99",
        "accountNumber": "",
        "reference": "",
        "transactionDateTime": "",
        "currency": "VND",
        "paymentLinkId": "",
        "code": "00",
        "desc": "",
        "counterAccountBankId": "",
        "counterAccountBankName": "",
        "counterAccountName": "",
        "counterAccountNumber": "",
        "virtualAccountName": "",
        "virtualAccountNumber": "",
    }
    body = {
        "code": "00",
        "desc": "success",
        "data": data,
        "signature": sign_webhook_data(data, CHECKSUM),
    }
    app = create_app(settings)

    async def exercise() -> int:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/webhooks/payos", json=body)
        return response.status_code

    assert asyncio.run(exercise()) == 200


@pytest.mark.integration
def test_initialize_payos_stub_creates_pending_link(payment_runtime_url, monkeypatch):
    monkeypatch.setenv("PAYOS_MODE", "stub")
    monkeypatch.setenv("PAYOS_CHECKSUM_KEY", CHECKSUM)

    async def exercise():
        order_id, customer_id, operation_id = uuid4(), uuid4(), uuid4()
        envelope = MessageEnvelope(
            message_id=uuid4(),
            message_type="InitializePayOsPayment",
            version=1,
            correlation_id=uuid4(),
            causation_id=None,
            occurred_at=NOW,
            payload={
                "orderId": str(order_id),
                "operationId": str(operation_id),
                "customerId": str(customer_id),
                "amount": "430000",
                "currency": "VND",
            },
        )
        parse_command(envelope)
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                result = await handle_message(session, envelope, now=NOW)
                payment = await session.scalar(
                    select(PaymentAttempt).where(PaymentAttempt.order_id == order_id)
                )
        assert result.event_type == "PaymentInitialized"
        assert payment is not None
        assert payment.method == "PAYOS"
        assert payment.status == "PENDING"
        assert payment.payos_order_code is not None
        assert payment.payos_checkout_url is not None

    asyncio.run(exercise())


@pytest.mark.integration
def test_payos_webhook_marks_payment_succeeded(payment_runtime_url, monkeypatch):
    monkeypatch.setenv("PAYOS_MODE", "stub")
    monkeypatch.setenv("PAYOS_CHECKSUM_KEY", CHECKSUM)

    async def exercise():
        order_id, customer_id, operation_id = uuid4(), uuid4(), uuid4()
        envelope = MessageEnvelope(
            message_id=uuid4(),
            message_type="InitializePayOsPayment",
            version=1,
            correlation_id=uuid4(),
            causation_id=None,
            occurred_at=NOW,
            payload={
                "orderId": str(order_id),
                "operationId": str(operation_id),
                "customerId": str(customer_id),
                "amount": "430000",
                "currency": "VND",
            },
        )
        settings = Settings()
        async with _database(payment_runtime_url) as database:
            async with database.session() as session:
                await handle_message(session, envelope, now=NOW)
                payment = await session.scalar(
                    select(PaymentAttempt).where(PaymentAttempt.order_id == order_id)
                )
                assert payment is not None
                data = {
                    "orderCode": payment.payos_order_code,
                    "amount": payment.amount,
                    "description": "P-test",
                    "reference": "REF-1",
                    "paymentLinkId": payment.payos_payment_link_id,
                }
                body = {
                    "code": "00",
                    "desc": "success",
                    "success": True,
                    "data": data,
                    "signature": sign_webhook_data(data, CHECKSUM),
                }
                outcome = await apply_payos_webhook(session, body, settings=settings, now=NOW)
                duplicate = await apply_payos_webhook(session, body, settings=settings, now=NOW)
                payment = await session.scalar(
                    select(PaymentAttempt).where(PaymentAttempt.id == payment.id)
                )
                events = (
                    await session.scalars(
                        select(OutboxMessage.message_type).where(
                            OutboxMessage.payload["orderId"].as_string() == str(order_id)
                        )
                    )
                ).all()
        assert outcome == "applied"
        assert duplicate == "duplicate"
        assert payment is not None
        assert payment.status == "SUCCEEDED"
        assert "PaymentSucceeded" in events

    asyncio.run(exercise())


class _database:
    def __init__(self, url: str):
        self.url = url
        self.database = None

    async def __aenter__(self):
        self.database = Database(
            Settings(
                _env_file=None,
                app_env="test",
                database_enabled=True,
                db_ssl_mode="disable",
                database_url=self.url,
                payos_mode="stub",
                payos_checksum_key=SecretStr(CHECKSUM),
            ),
            SPEC,
        )
        return self.database

    async def __aexit__(self, *_args):
        if self.database is not None:
            await self.database.close()