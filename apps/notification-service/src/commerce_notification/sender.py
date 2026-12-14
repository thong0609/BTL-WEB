"""Send pending emails over SMTP, one row at a time, with backoff on failure.

A crash after the SMTP server accepted a message but before SENT is committed sends it
again on restart (at-least-once). The Message-ID stays the same, so mail clients can
recognise the repeat.
"""

import asyncio
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from commerce_notification.models import DeliveryStatus, OrderNotification
from commerce_notification.settings import Settings

BATCH = 20


class Transport(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


class SmtpTransport:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _send(self, message: EmailMessage) -> None:
        s = self._settings
        context = ssl.create_default_context()
        smtp: smtplib.SMTP
        if s.smtp_security == "tls":
            smtp = smtplib.SMTP_SSL(
                s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context
            )
        else:
            smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
        with smtp:
            if s.smtp_security == "starttls":
                smtp.starttls(context=context)
            if s.smtp_username and s.smtp_password:
                smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
            smtp.send_message(message)

    async def send(self, message: EmailMessage) -> None:
        await asyncio.to_thread(self._send, message)


def build_message(row: OrderNotification, sender: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = row.recipient
    message["Subject"] = row.subject
    # Derived from the row only, so a resend after a crash carries the same Message-ID.
    message["Message-ID"] = f"<{row.id.hex}@commerce.local>"
    message.set_content(row.text_body)
    message.add_alternative(row.html_body, subtype="html")
    return message


def backoff(attempt: int) -> timedelta:
    """30s, 1m, 2m, ... capped at one hour."""
    return timedelta(seconds=min(30 * 2 ** (attempt - 1), 3600))


async def send_due(
    sessions: async_sessionmaker[AsyncSession], transport: Transport, settings: Settings
) -> dict[str, int]:
    counts = {"sent": 0, "retry": 0, "failed": 0}
    for _ in range(BATCH):
        async with sessions() as session, session.begin():
            # The database's clock, the one that sets next_attempt_at on insert. The worker's
            # own clock may run behind it (Docker's VM), which used to hide due emails.
            now: datetime = (await session.execute(select(func.now()))).scalar_one()
            row = await session.scalar(
                select(OrderNotification)
                .where(
                    OrderNotification.status == DeliveryStatus.PENDING,
                    OrderNotification.next_attempt_at <= now,
                )
                .order_by(OrderNotification.next_attempt_at, OrderNotification.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                break
            # The row stays locked while SMTP runs, so a second worker skips it.
            try:
                await transport.send(build_message(row, settings.mail_from))
            except Exception as exc:  # SMTP, network or a message the server refused
                row.attempt_count += 1
                row.last_error = type(exc).__name__
                if row.attempt_count >= settings.notification_max_attempts:
                    row.status = DeliveryStatus.FAILED
                    counts["failed"] += 1
                else:
                    row.next_attempt_at = now + backoff(row.attempt_count)
                    counts["retry"] += 1
            else:
                row.attempt_count += 1
                row.status = DeliveryStatus.SENT
                row.sent_at = now
                row.last_error = None
                counts["sent"] += 1
    return counts
