"""Request and response bodies for registration, login and account linking."""

import re
import unicodedata
from email.errors import MessageError
from email.headerregistry import Address
from email.utils import parseaddr
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, StringConstraints

from commerce_backend_common.schemas import ApiModel
from commerce_identity.emails import normalize_email
from commerce_identity.text_safety import has_unstorable_text

# One "@" separating a non-empty local part and a dotted domain, with no whitespace.
_EMAIL_SHAPE = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)+")
# RFC 5322 special/separator characters that can split recipients, add display names,
# embed comments, or quote/route addresses when passed to email headers.
_EMAIL_FORBIDDEN_CHARS = frozenset(',;:<>()"\\[]')

FULL_NAME_MAX_LENGTH = 150
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128


def _has_forbidden_email_char(email: str) -> bool:
    return any(
        ch in _EMAIL_FORBIDDEN_CHARS or ch.isspace() or unicodedata.category(ch).startswith("C")
        for ch in email
    )


def _normalized_email(value: str) -> str:
    """Normalize and strictly validate a single bare email address (addr-spec)."""
    if has_unstorable_text(value):
        raise ValueError("Email is not valid")
    email = normalize_email(value)
    if _has_forbidden_email_char(email) or not _EMAIL_SHAPE.fullmatch(email):
        raise ValueError("Email is not valid")
    display_name, addr_spec = parseaddr(email, strict=True)
    if display_name or addr_spec != email:
        raise ValueError("Email is not valid")
    if email.isascii():
        try:
            parsed = Address(addr_spec=email)
        except (ValueError, MessageError):
            raise ValueError("Email is not valid") from None
        if parsed.display_name or parsed.addr_spec != email:
            raise ValueError("Email is not valid")
    return email


def _storable_name(value: str) -> str:
    if has_unstorable_text(value):
        raise ValueError("Full name is not valid")
    return value


Email = Annotated[str, StringConstraints(strict=True), AfterValidator(_normalized_email)]
# Strings stay strict so numbers are not turned into text. Lengths count code points.
FullName = Annotated[
    str,
    StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=FULL_NAME_MAX_LENGTH
    ),
    AfterValidator(_storable_name),
]
NewPassword = Annotated[
    str,
    StringConstraints(strict=True, min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH),
]
# No minimum beyond "not empty": a login must not reveal or depend on the password policy.
# The maximum equals the registration maximum, so no real password is longer than this.
LoginPassword = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=PASSWORD_MAX_LENGTH)
]


# The date of the privacy policy the person agreed to (DEC-35).
PolicyVersion = Annotated[
    str, StringConstraints(strict=True, pattern=r"^20[0-9]{2}-[01][0-9]-[0-3][0-9]$")
]


class PrivacyConsentRequest(ApiModel):
    policy_version: PolicyVersion


class RegisterRequest(ApiModel):
    email: Email
    full_name: FullName
    password: NewPassword
    # Ticking "I agree" sends the policy's version; without it there is no account (DEC-35).
    accepted_policy_version: PolicyVersion
    # Language of the verification email (DEC-33).
    locale: Literal["vi", "en"] = "vi"


class LoginRequest(ApiModel):
    email: Email
    password: LoginPassword


class ForgotPasswordRequest(ApiModel):
    email: Email
    # Language of the email. The web sends the language the page is shown in.
    locale: Literal["vi", "en"] = "vi"


# Loose on purpose: a value of the wrong shape gets the same 400 as an expired link.
ResetToken = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=128)]


class ResetPasswordRequest(ApiModel):
    token: ResetToken
    password: NewPassword


class VerifyEmailRequest(ApiModel):
    token: ResetToken


class ResendVerificationRequest(ApiModel):
    locale: Literal["vi", "en"] = "vi"


class MarkVerifiedRequest(ApiModel):
    email: Email


class LinkBeginRequest(ApiModel):
    password: LoginPassword


class UserResponse(ApiModel):
    id: UUID
    email: str
    full_name: str
    role: Literal["CUSTOMER", "ADMIN"]
    status: Literal["ACTIVE", "DISABLED"]
    # DEC-33: Order accepts no order from a CUSTOMER until this is true.
    email_verified: bool
    # The privacy policy version the user agreed to; null when never asked (DEC-35).
    privacy_policy_version: str | None


class TokenResponse(ApiModel):
    access_token: str
    expires_in: int
    user: UserResponse


class IdentityResponse(ApiModel):
    provider: Literal["GOOGLE"]
    email: str | None


class IdentitiesResponse(ApiModel):
    has_password: bool
    identities: list[IdentityResponse]
