import asyncio
import smtplib
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import pytest
import structlog
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update

from commerce_backend_common.database import Database
from commerce_backend_common.messaging import MessageEnvelope
from commerce_backend_common.order_events import (
    ORDER_STATUS_CHANGED,
    ORDER_STATUS_CHANGED_ROUTE,
    OrderStatusChanged,
)
from commerce_notification.db import SPEC
from commerce_notification.handling import NotificationMessageError, record
from commerce_notification.models import DeliveryStatus, OrderNotification
from commerce_notification.sender import backoff, build_message, send_due
from commerce_notification.settings import Settings
from commerce_notification.templates import EMAIL_STATUSES, WORDING, format_vnd, render

ROOT = Path(__file__).resolve().parents[1]
WEB = "http://localhost:3100"


def payload(**changes):
    values = {
        "orderId": str(uuid4()),
        "orderNumber": "ORD-20261212-0001",
        "customerId": str(uuid4()),
        "customerEmail": "khach@example.test",
        "fromStatus": "PROCESSING",
        "toStatus": "AWAITING_CONFIRMATION",
        "reason": None,
        "totalAmount": "1234567",
        "currency": "VND",
        "paymentMethod": "COD",
    }
    values.update(changes)
    return values


def envelope(body, message_type=ORDER_STATUS_CHANGED):
    return MessageEnvelope(
        message_id=uuid4(),
        message_type=message_type,
        version=1,
        correlation_id=uuid4(),
        causation_id=None,
        occurred_at=datetime.now(UTC),
        payload=body,
    )


def test_vnd_amounts_are_written_the_way_each_language_writes_numbers():
    assert format_vnd("1234567") == "1.234.567 ₫"
    assert format_vnd("0") == "0 ₫"
    assert format_vnd("1234567", "en") == "₫1,234,567"


def test_events_without_a_locale_are_older_orders_and_get_vietnamese():
    event = OrderStatusChanged.model_validate(payload())
    assert event.locale == "vi"
    assert render(event, WEB).subject.startswith("Đã nhận đơn hàng")


def test_english_orders_get_english_emails():
    body = payload(toStatus="REJECTED", reason="INSUFFICIENT_STOCK", locale="en")
    email = render(OrderStatusChanged.model_validate(body), WEB)
    assert email.subject == "Order ORD-20261212-0001 could not be fulfilled"
    assert "Total: ₫1,234,567" in email.text
    assert "Payment: Cash on delivery (COD)" in email.text
    assert "Reason: Some products are no longer in stock." in email.text
    assert '<html lang="en">' in email.html and "View order" in email.html
    assert "Đơn" not in email.text


def test_both_languages_word_every_status_reason_and_payment():
    vi, en = WORDING["vi"], WORDING["en"]
    for words in (vi, en):
        assert set(words.subject) == set(words.message) == EMAIL_STATUSES
        assert set(words.payment) == {"COD", "SIMULATED", "PAYOS"}
    assert set(vi.reasons) == set(en.reasons)


def test_an_unknown_locale_is_a_contract_error():
    with pytest.raises(ValidationError):
        OrderStatusChanged.model_validate(payload(locale="fr"))


def test_email_shows_order_number_total_and_link():
    body = payload()
    email = render(OrderStatusChanged.model_validate(body), WEB + "/")
    assert email.subject == "Đã nhận đơn hàng ORD-20261212-0001"
    assert "1.234.567 ₫" in email.text and "Thanh toán khi nhận hàng (COD)" in email.text
    assert f"{WEB}/orders/{body['orderId']}" in email.text
    assert f'href="{WEB}/orders/{body["orderId"]}"' in email.html


def test_reason_codes_are_translated_and_typed_reasons_are_escaped():
    rejected = render(
        OrderStatusChanged.model_validate(
            payload(toStatus="REJECTED", reason="INSUFFICIENT_STOCK")
        ),
        WEB,
    )
    assert "Lý do: Một số sản phẩm không còn đủ hàng." in rejected.text
    typed = "<script>alert(1)</script> & đổi ý"
    cancelled = render(
        OrderStatusChanged.model_validate(payload(toStatus="CANCELLED", reason=typed)), WEB
    )
    assert f"Lý do: {typed}" in cancelled.text
    assert "<script>" not in cancelled.html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; đổi ý" in cancelled.html


def test_reason_is_shown_only_for_cancelled_and_rejected():
    email = render(
        OrderStatusChanged.model_validate(payload(toStatus="SHIPPING", reason="ignored")), WEB
    )
    assert "Lý do" not in email.text


def test_steps_the_customer_does_not_hear_about_send_nothing():
    with pytest.raises(ValueError):
        render(OrderStatusChanged.model_validate(payload(toStatus="PROCESSING")), WEB)


def test_settings_refuse_plain_smtp_to_a_remote_server():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, smtp_host="smtp.example.com")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, smtp_username="user", smtp_password="secret-password")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, smtp_security="starttls", smtp_username="only-user")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mail_from="a@b.test\r\nBcc: x@y.test")
    remote = Settings(
        _env_file=None,
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_security="starttls",
        smtp_username="user",
        smtp_password="secret-password",
    )
    assert "secret-password" not in repr(remote)
    assert Settings(_env_file=None, smtp_host="mailpit").smtp_security == "none"
    blank = Settings(_env_file=None, smtp_host="mailpit", smtp_username="", smtp_password="")
    assert blank.smtp_username is None and blank.smtp_password is None


@pytest.mark.parametrize(
    "message",
    [
        envelope(payload(), message_type="OrderCreated"),
        envelope(payload(totalAmount="-5")),
        envelope(payload(toStatus="LOST")),
        envelope({"orderId": "not-a-uuid"}),
    ],
)
def test_messages_that_can_never_be_handled_are_refused(message):
    # Refused before any database work: the worker dead-letters them.
    with pytest.raises(NotificationMessageError):
        asyncio.run(record(None, message, WEB))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "body",
    [
        payload(toStatus="PROCESSING", fromStatus=None),
        payload(toStatus="CANCELLING"),
        payload(customerEmail=None),
    ],
)
def test_statuses_without_email_and_orders_without_address_are_ignored(body):
    assert asyncio.run(record(None, envelope(body), WEB)) == "ignored"  # type: ignore[arg-type]


def test_message_is_multipart_with_a_stable_message_id():
    row = OrderNotification(
        id=uuid4(),
        recipient="khach@example.test",
        subject="Đơn hàng ORD-1 đang được giao",
        text_body="xin chào\n",
        html_body="<p>xin chào</p>",
    )
    message = build_message(row, "Commerce <no-reply@commerce.local>")
    assert message["To"] == "khach@example.test"
    assert message["Subject"] == "Đơn hàng ORD-1 đang được giao"
    assert row.id.hex in message["Message-ID"]
    assert message.get_content_type() == "multipart/alternative"
    assert build_message(row, "x@commerce.local")["Message-ID"] == message["Message-ID"]


def test_backoff_doubles_and_is_capped_at_one_hour():
    assert [backoff(n).total_seconds() for n in (1, 2, 3)] == [30, 60, 120]
    assert backoff(20) == timedelta(hours=1)


@pytest.fixture(scope="module")
def notification_runtime_url(postgres_test):
    env = postgres_test["env"]
    password = quote(postgres_test["password"], safe="")
    port = postgres_test["port"]
    _database_command("bootstrap", "--target", "test", "--apply", env=env)
    service_env = dict(env)
    service_env.update(
        DB_SSL_MODE="disable",
        SERVICE_NAME="notification-service",
        DB_SCHEMA="commerce_notifications",
        DATABASE_URL=f"postgresql://notification_runtime:{password}@127.0.0.1:{port}/commerce_test",
        MIGRATION_DATABASE_URL=(
            f"postgresql://notification_migrator:{password}@127.0.0.1:{port}/commerce_test"
        ),
    )
    _database_command("upgrade", "--service", "notification-service", "--apply", env=service_env)
    return f"postgresql+asyncpg://notification_runtime:{password}@127.0.0.1:{port}/commerce_test"


@asynccontextmanager
async def notification_database(url):
    database = Database(
        Settings(
            _env_file=None,
            app_env="test",
            database_enabled=True,
            db_ssl_mode="disable",
            database_url=url,
        ),
        SPEC,
    )
    try:
        async with database.session() as session, session.begin():
            await session.execute(delete(OrderNotification))
        yield database
    finally:
        await database.close()


class RecordingTransport:
    def __init__(self, failures=0):
        self.failures = failures
        self.sent = []

    async def send(self, message):
        if self.failures:
            self.failures -= 1
            raise smtplib.SMTPRecipientsRefused({"khach@example.test": (550, b"private reply")})
        self.sent.append(message)


async def rows(database):
    async with database.session() as session:
        return list((await session.scalars(select(OrderNotification))).all())


async def make_due(database):
    async with database.session() as session, session.begin():
        await session.execute(
            # The database's clock, as the sender uses: the test machine's may differ from it.
            update(OrderNotification).values(next_attempt_at=func.now() - timedelta(seconds=1))
        )


@pytest.mark.integration
def test_each_order_status_is_queued_once(notification_runtime_url):
    async def exercise():
        async with notification_database(notification_runtime_url) as database:
            body = payload()
            first = envelope(body)
            async with database.session() as session:
                assert await record(session, first, WEB) == "queued"
                # Redelivered, or republished by Order's outbox under a new message id.
                assert await record(session, first, WEB) == "duplicate"
                assert await record(session, envelope(body), WEB) == "duplicate"
                assert (
                    await record(
                        session,
                        envelope(payload(toStatus="SHIPPING", orderId=body["orderId"])),
                        WEB,
                    )
                    == "queued"
                )
            stored = await rows(database)
        assert sorted(row.to_status for row in stored) == ["AWAITING_CONFIRMATION", "SHIPPING"]
        original = next(row for row in stored if row.to_status == "AWAITING_CONFIRMATION")
        assert original.source_message_id == first.message_id
        assert original.recipient == "khach@example.test"
        assert original.status == DeliveryStatus.PENDING and original.attempt_count == 0

    asyncio.run(exercise())


@pytest.mark.integration
def test_pending_emails_are_sent_once(notification_runtime_url):
    async def exercise():
        async with notification_database(notification_runtime_url) as database:
            async with database.session() as session:
                await record(session, envelope(payload()), WEB)
            transport = RecordingTransport()
            settings = Settings(_env_file=None)
            assert await send_due(database.session_factory, transport, settings) == {
                "sent": 1,
                "retry": 0,
                "failed": 0,
            }
            assert await send_due(database.session_factory, transport, settings) == {
                "sent": 0,
                "retry": 0,
                "failed": 0,
            }
            (row,) = await rows(database)
        assert len(transport.sent) == 1
        assert transport.sent[0]["To"] == "khach@example.test"
        assert row.status == DeliveryStatus.SENT and row.sent_at is not None
        assert row.attempt_count == 1 and row.last_error is None

    asyncio.run(exercise())


@pytest.mark.integration
def test_smtp_failures_back_off_then_give_up(notification_runtime_url):
    async def exercise():
        async with notification_database(notification_runtime_url) as database:
            async with database.session() as session:
                await record(session, envelope(payload()), WEB)
            transport = RecordingTransport(failures=5)
            settings = Settings(_env_file=None, notification_max_attempts=3)
            async with database.session() as session:
                before = (await session.execute(select(func.now()))).scalar_one()
            assert (await send_due(database.session_factory, transport, settings))["retry"] == 1
            (row,) = await rows(database)
            assert row.status == DeliveryStatus.PENDING and row.attempt_count == 1
            assert row.next_attempt_at >= before + timedelta(seconds=29)
            # The SMTP reply can echo the address; only the exception class is kept.
            assert row.last_error == "SMTPRecipientsRefused"
            # Not due yet: nothing is attempted.
            assert await send_due(database.session_factory, transport, settings) == {
                "sent": 0,
                "retry": 0,
                "failed": 0,
            }
            await make_due(database)
            assert (await send_due(database.session_factory, transport, settings))["retry"] == 1
            await make_due(database)
            assert (await send_due(database.session_factory, transport, settings))["failed"] == 1
            await make_due(database)
            assert not any((await send_due(database.session_factory, transport, settings)).values())
            (row,) = await rows(database)
        assert row.status == DeliveryStatus.FAILED and row.attempt_count == 3
        assert transport.sent == []

    asyncio.run(exercise())


@pytest.mark.integration
def test_two_senders_never_send_the_same_email(notification_runtime_url):
    async def exercise():
        async with notification_database(notification_runtime_url) as database:
            order_id = str(uuid4())
            async with database.session() as session:
                for status in ("AWAITING_CONFIRMATION", "PREPARING", "SHIPPING", "COMPLETED"):
                    await record(session, envelope(payload(orderId=order_id, toStatus=status)), WEB)
            transport = RecordingTransport()
            settings = Settings(_env_file=None)
            await asyncio.gather(
                send_due(database.session_factory, transport, settings),
                send_due(database.session_factory, transport, settings),
            )
            stored = await rows(database)
        assert len(transport.sent) == 4
        assert len({message["Message-ID"] for message in transport.sent}) == 4
        assert all(row.status == DeliveryStatus.SENT for row in stored)

    asyncio.run(exercise())


class NoDatabase:
    @asynccontextmanager
    async def session(self):
        yield None


@pytest.mark.integration
def test_order_events_reach_the_queue_and_invalid_ones_are_dead_lettered(rabbitmq_test):
    from commerce_backend_common.messaging import Broker, receive_message
    from commerce_backend_common.messaging_topology import (
        EVENTS,
        NOTIFICATION_QUEUE,
        declare_topology,
    )
    from commerce_notification.worker import on_message

    async def exercise():
        settings = Settings(_env_file=None, broker_enabled=True, broker_url=rabbitmq_test["url"])
        broker = Broker(settings, role="notification-test")
        try:
            await broker.open()
            channel = await broker.ready_channel()
            # Order declares the subscriber queue too, so its outbox can publish first.
            await declare_topology(channel, "order-service")
            await declare_topology(channel, "notification-service")
            queue = await channel.get_queue(NOTIFICATION_QUEUE)
            dead = await channel.get_queue(f"{NOTIFICATION_QUEUE}.dead")
            await queue.purge()
            await dead.purge()

            good = envelope(payload())
            await broker.publish(EVENTS, ORDER_STATUS_CHANGED_ROUTE, good)
            delivered = await receive_message(queue)
            assert delivered.message_id == str(good.message_id)
            await delivered.ack()

            bad = envelope(payload(totalAmount="-1"))
            await broker.publish(EVENTS, ORDER_STATUS_CHANGED_ROUTE, bad)
            message = await receive_message(queue)
            await on_message(NoDatabase(), settings, message, structlog.get_logger())  # type: ignore[arg-type]
            parked = await receive_message(dead)
            assert parked.message_id == str(bad.message_id)
            await parked.ack()
        finally:
            await broker.close()

    asyncio.run(exercise())


def _database_command(*arguments, env):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/database.py"), *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result
