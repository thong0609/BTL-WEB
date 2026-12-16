"""The email verification email (DEC-33), sent over the same SMTP transport as reset links.

Like the reset email it is sent by Identity after the response, never stored, and a failed
send is logged by exception class only. The token goes in the URL fragment (``#token=``).

Nothing is sent to the domains reserved for examples and tests (RFC 2606 and RFC 6761): no
mailbox there can receive it, and the bounce would only reach the shop's own sender. Those
accounts stay unverified.
"""

import html
import logging
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Final

from commerce_identity.email_verification import IssuedVerification
from commerce_identity.reset_mail import Locale, SmtpTransport, Transport
from commerce_identity.settings import Settings

logger = logging.getLogger(__name__)

_RESERVED_DOMAINS: Final = ("example.com", "example.net", "example.org")
_RESERVED_SUFFIXES: Final = (".test", ".example", ".invalid", ".localhost")

_TEXT = {
    "vi": {
        "subject": "Xác minh email của bạn",
        "greeting": "Chào {name},",
        "body": "Cảm ơn bạn đã đăng ký. Hãy xác minh địa chỉ email này để đặt hàng.",
        "action": "Xác minh email",
        "expiry": (
            "Liên kết hết hạn sau {hours} giờ. Bạn có thể gửi lại liên kết trong trang Tài khoản."
        ),
        "ignore": "Nếu bạn không đăng ký, hãy bỏ qua email này.",
    },
    "en": {
        "subject": "Verify your email",
        "greeting": "Hello {name},",
        "body": "Thank you for signing up. Verify this email address to place orders.",
        "action": "Verify email",
        "expiry": (
            "The link expires in {hours} hours. You can send a new one from your Account page."
        ),
        "ignore": "If you did not sign up, ignore this email.",
    },
}


def deliverable(email: str) -> bool:
    """False for an address at a domain reserved for examples and tests."""
    domain = email.rpartition("@")[2].lower().rstrip(".")
    return not (
        domain in _RESERVED_DOMAINS
        or any(
            domain == reserved[1:] or domain.endswith(reserved) for reserved in _RESERVED_SUFFIXES
        )
    )


@dataclass(frozen=True)
class VerifyMailer:
    transport: Transport
    sender: str
    web_base_url: str
    ttl_hours: int

    def link(self, token: str) -> str:
        return f"{self.web_base_url.rstrip('/')}/verify-email#token={token}"

    def build(self, issued: IssuedVerification, locale: Locale) -> EmailMessage:
        text = _TEXT[locale]
        link = self.link(issued.token)
        greeting = text["greeting"].format(name=issued.full_name)
        expiry = text["expiry"].format(hours=self.ttl_hours)
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = issued.email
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

    async def send(self, issued: IssuedVerification, locale: Locale) -> None:
        """Runs after the response. Never raises: there is no caller left to tell."""
        if not deliverable(issued.email):
            return
        try:
            await self.transport.send(self.build(issued, locale))
        except Exception as error:  # noqa: BLE001 - any failure is logged the same way.
            logger.warning("Verification email not sent: %s", type(error).__name__)


def build_verify_mailer(settings: Settings, transport: Transport | None = None) -> VerifyMailer:
    return VerifyMailer(
        transport=transport if transport is not None else SmtpTransport(settings),
        sender=settings.mail_from,
        web_base_url=str(settings.web_base_url),
        ttl_hours=settings.verify_link_ttl_hours,
    )
