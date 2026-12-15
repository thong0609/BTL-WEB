"""The password reset email, and sending it over SMTP.

Sent by Identity itself, after the response, not through notification-service: that service
stores each email body in its database, and this body holds a working credential. A failed
send is logged by exception class only and not retried; the user can ask for a new link.

The token goes in the URL fragment (``#token=``). Browsers never send the fragment to a
server, so it does not reach the web server's access log or a ``Referer`` header.
"""

import asyncio
import html
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Literal, Protocol

from commerce_identity.password_reset import IssuedReset
from commerce_identity.settings import Settings

logger = logging.getLogger(__name__)

Locale = Literal["vi", "en"]

_TEXT = {
    "vi": {
        "subject": "Đặt lại mật khẩu",
        "greeting": "Chào {name},",
        "body": "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn.",
        "action": "Đặt mật khẩu mới",
        "expiry": "Liên kết dùng được một lần và hết hạn sau {minutes} phút.",
        "ignore": "Nếu bạn không yêu cầu, hãy bỏ qua email này. Mật khẩu của bạn không đổi.",
    },
    "en": {
        "subject": "Reset your password",
        "greeting": "Hello {name},",
        "body": "We received a request to reset the password of your account.",
        "action": "Set a new password",
        "expiry": "The link works once and expires in {minutes} minutes.",
        "ignore": "If you did not ask for this, ignore this email. Your password stays the same.",
    },
}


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


@dataclass(frozen=True)
class ResetMailer:
    transport: Transport
    sender: str
    web_base_url: str
    ttl_minutes: int

    def link(self, token: str) -> str:
        return f"{self.web_base_url.rstrip('/')}/reset-password#token={token}"

    def build(self, reset: IssuedReset, locale: Locale) -> EmailMessage:
        text = _TEXT[locale]
        link = self.link(reset.token)
        greeting = text["greeting"].format(name=reset.full_name)
        expiry = text["expiry"].format(minutes=self.ttl_minutes)
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = reset.email
        message["Subject"] = text["subject"]
        message["Message-ID"] = make_msgid(domain="commerce.local")
        message.set_content(
            f"{greeting}\n\n{text['body']}\n\n{text['action']}: {link}\n\n"
            f"{expiry}\n{text['ignore']}\n"
        )
        message.add_alternative(
            f"<p>{html.escape(greeting)}</p>"
            f"<p>{html.escape(text['body'])}</p>"
            f'<p><a href="{html.escape(link)}">{html.escape(text["action"])}</a></p>'
            f"<p>{html.escape(expiry)}<br>{html.escape(text['ignore'])}</p>",
            subtype="html",
        )
        return message

    async def send(self, reset: IssuedReset, locale: Locale) -> None:
        """Runs after the response. Never raises: there is no caller left to tell."""
        try:
            await self.transport.send(self.build(reset, locale))
        except Exception as error:  # noqa: BLE001 - any failure is logged the same way.
            # Class name only: SMTP replies can echo the address, and the message holds the link.
            logger.warning("Password reset email not sent: %s", type(error).__name__)


def build_mailer(settings: Settings, transport: Transport | None = None) -> ResetMailer:
    return ResetMailer(
        transport=transport if transport is not None else SmtpTransport(settings),
        sender=settings.mail_from,
        web_base_url=str(settings.web_base_url),
        ttl_minutes=settings.reset_link_ttl_minutes,
    )
