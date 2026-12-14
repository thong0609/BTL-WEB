"""Consume notification.events into pending emails and send them over SMTP."""

import argparse
import asyncio

import structlog
from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError
from structlog.typing import FilteringBoundLogger

from commerce_backend_common.database import Database, DatabaseConfigurationError
from commerce_backend_common.logging import configure_logging
from commerce_backend_common.messaging import (
    Broker,
    BrokerConfigurationError,
    BrokerError,
    parse_envelope,
)
from commerce_backend_common.messaging_topology import NOTIFICATION_QUEUE, declare_topology
from commerce_backend_common.messaging_worker import monitor
from commerce_notification.db import SPEC
from commerce_notification.handling import NotificationMessageError, record
from commerce_notification.sender import SmtpTransport, Transport, send_due
from commerce_notification.settings import Settings


async def on_message(
    database: Database,
    settings: Settings,
    message: AbstractIncomingMessage,
    log: FilteringBoundLogger,
) -> None:
    try:
        envelope = parse_envelope(message.body, max_bytes=settings.broker_max_message_bytes)
        async with database.session() as session:
            outcome = await record(session, envelope, str(settings.web_base_url))
    except (NotificationMessageError, ValidationError, BrokerError) as exc:
        # Never valid: dead-letter it. Log the reason only, never the payload (it has an email).
        log.warning("message_rejected", reason=getattr(exc, "args", ["INVALID"])[0])
        await message.reject(requeue=False)
        return
    except Exception as exc:
        log.warning("message_retry", error=type(exc).__name__)
        # A short pause so an outage (database down) is not a tight redelivery loop.
        await asyncio.sleep(1)
        await message.reject(requeue=True)
        return
    await message.ack()
    if outcome != "ignored":
        log.info("notification_recorded", outcome=outcome, message_id=str(envelope.message_id))


async def send_loop(
    database: Database, transport: Transport, settings: Settings, log: FilteringBoundLogger
) -> None:
    while True:
        try:
            counts = await send_due(database.session_factory, transport, settings)
            if any(counts.values()):
                log.info("emails_processed", **counts)
        except Exception as exc:
            log.warning("send_tick_failed", error=type(exc).__name__)
        await asyncio.sleep(2)


async def run_business(settings: Settings) -> None:
    if not settings.broker_enabled:
        raise BrokerConfigurationError("Enable BROKER_ENABLED before running the business worker")
    if not settings.database_enabled or not settings.database_url:
        raise DatabaseConfigurationError("Enable DATABASE_ENABLED with DATABASE_URL")
    configure_logging()
    log = structlog.get_logger().bind(service=settings.service_name, mode="business")
    database = Database(settings, SPEC)
    broker = Broker(settings, role="worker")
    sender: asyncio.Task[None] | None = None
    try:
        await broker.open()
        channel = await broker.ready_channel()
        await declare_topology(channel, settings.service_name)
        queue = await channel.get_queue(NOTIFICATION_QUEUE)
        sender = asyncio.create_task(send_loop(database, SmtpTransport(settings), settings, log))

        async def callback(incoming: AbstractIncomingMessage) -> None:
            await on_message(database, settings, incoming, log)

        await queue.consume(callback)
        log.info("worker_started", queue=NOTIFICATION_QUEUE)
        await asyncio.Future()
    finally:
        if sender is not None:
            sender.cancel()
        await broker.close()
        await database.close()
        log.info("worker_stopped")


def worker_main(settings_factory: type[Settings]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="Start connectivity monitor (no business consumers)"
    )
    parser.add_argument(
        "--consume", action="store_true", help="Consume order events and send emails"
    )
    parser.add_argument("--once", action="store_true", help="Check broker once and exit")
    args = parser.parse_args()
    settings = settings_factory()
    if args.consume:
        try:
            asyncio.run(run_business(settings))
            return 0
        except KeyboardInterrupt:
            return 0
        except Exception as exc:
            print(
                f"Worker stopped ({type(exc).__name__}); verify database and broker configuration"
            )
            return 1
    if args.run:
        try:
            asyncio.run(monitor(settings, once=args.once))
            return 0
        except KeyboardInterrupt:
            return 0
        except Exception as exc:
            print(f"Worker stopped ({type(exc).__name__}); verify broker configuration")
            return 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(worker_main(Settings))
