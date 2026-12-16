"""Email verification (DEC-33): prove the account's mailbox before the first order.

The link works like a password reset link (see ``password_reset``): 256 random bits sent only
in the email, only the SHA-256 stored, one working link per account (asking again marks the
older ones used, with the user row locked), once, until ``expires_at``.

An account counts as verified when ``users.email_verified_at`` is set. That happens with the
link, with a password reset (the reset link reached the mailbox), at Google sign-up (Google
proved the mailbox), or when an ADMIN marks it on the owner's word. It is never cleared.

Every failure of a verify is the same 400, so the answer does not say whether a link was never
issued, already used, expired or belongs to a disabled account. Using a link of an account
that is already verified succeeds: a second click on the same email is not an error.
"""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.models import EmailVerificationToken, User
from commerce_identity.password_reset import RESET_TOKEN_BYTES, hash_reset_token


@dataclass(frozen=True)
class IssuedVerification:
    """What the email needs. The token is never logged or stored."""

    email: str
    full_name: str
    token: str = field(repr=False)


def invalid_verify_link() -> ServiceError:
    return ServiceError(
        400, "VERIFY_LINK_INVALID", "This verification link is invalid or has expired"
    )


def already_verified() -> ServiceError:
    return ServiceError(409, "EMAIL_ALREADY_VERIFIED", "This email address is already verified")


async def issue_verification(
    session: AsyncSession, *, user_id: UUID, ttl: timedelta, clock: Callable[[], datetime]
) -> IssuedVerification:
    """Store a new link for an ACTIVE, unverified account.

    Raises ``already_verified`` (409), or 403 for an account that is not ACTIVE.
    """
    token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
    token_hash = hash_reset_token(token)
    assert token_hash is not None
    now = clock()
    async with session.begin():
        user = (
            await session.execute(
                select(User)
                .where(User.id == user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            raise ServiceError(403, "FORBIDDEN", "Permission denied")
        if user.email_verified_at is not None:
            raise already_verified()
        await session.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        session.add(
            EmailVerificationToken(user_id=user.id, token_hash=token_hash, expires_at=now + ttl)
        )
        return IssuedVerification(email=user.email, full_name=user.full_name, token=token)


async def verify_email(session: AsyncSession, *, token: str, clock: Callable[[], datetime]) -> None:
    """Mark the account of the link verified. Raises ``invalid_verify_link``."""
    token_hash = hash_reset_token(token)
    if token_hash is None:
        raise invalid_verify_link()  # Not a token we issued: no database access.
    async with session.begin():
        now = clock()
        row = (
            await session.execute(
                select(EmailVerificationToken)
                .where(EmailVerificationToken.token_hash == token_hash)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None:
            raise invalid_verify_link()
        user = (
            await session.execute(
                select(User)
                .where(User.id == row.user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        if user.status != "ACTIVE":
            raise invalid_verify_link()
        if user.email_verified_at is not None:
            return  # Clicked twice, or verified some other way meanwhile.
        if row.used_at is not None or now >= row.expires_at:
            raise invalid_verify_link()
        user.email_verified_at = now
        await session.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )


async def mark_verified(
    session: AsyncSession, *, email: str, clock: Callable[[], datetime]
) -> None:
    """An ADMIN vouches for the mailbox (the owner called the shop). ``email`` is normalized.

    404 for an unknown email; an account already verified is left as it is.
    """
    async with session.begin():
        user = (
            await session.execute(select(User).where(User.email == email).with_for_update())
        ).scalar_one_or_none()
        if user is None:
            raise ServiceError(404, "NOT_FOUND", "No account has this email")
        if user.email_verified_at is None:
            user.email_verified_at = clock()
