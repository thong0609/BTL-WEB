"""Forgotten password: issue an emailed link, then set a new password with it.

The token is 256 random bits sent only in the email. Only its SHA-256 is stored, like the
refresh tokens: there is nothing to brute-force, so no salt or slow hash is needed.

Rules:

* Only the newest link of an account works. Asking again marks the older ones used. The user
  row is locked while that happens, so two requests at once still leave one working link.
* A link works once, until ``expires_at``. Using it sets the new password, marks every link of
  the account used and revokes every refresh session: whoever was signed in with the old
  password is signed out.
* An unknown email, an account without a usable state (DISABLED) and a working request get the
  same answer from the route. A Google-only account (no password) may set one: holding the
  mailbox is the proof the link asks for, and Google itself proved that mailbox at sign-in.
* Every failure of a reset is the same 400, so the answer does not say whether a link was
  never issued, already used, expired or belongs to a disabled account.
"""

import hashlib
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.models import PasswordResetToken, RefreshSession, User
from commerce_identity.passwords import hash_password

RESET_TOKEN_BYTES: Final = 32
# token_urlsafe(32) always yields exactly 43 characters of the URL-safe alphabet.
_TOKEN_PATTERN: Final = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class IssuedReset:
    """What the email needs. The token is never logged or stored."""

    email: str
    full_name: str
    token: str = field(repr=False)


def invalid_reset_link() -> ServiceError:
    return ServiceError(400, "RESET_LINK_INVALID", "This reset link is invalid or has expired")


def hash_reset_token(token: str) -> str | None:
    """SHA-256 hex digest, or None when the value cannot be a token this service issued."""
    if _TOKEN_PATTERN.fullmatch(token) is None:
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


async def request_password_reset(
    session: AsyncSession, *, email: str, ttl: timedelta, clock: Callable[[], datetime]
) -> IssuedReset | None:
    """Store a new link for an ACTIVE account. None when there is nothing to send.

    ``email`` must already be normalized.
    """
    token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
    token_hash = hash_reset_token(token)
    assert token_hash is not None
    now = clock()
    async with session.begin():
        user = (
            await session.execute(select(User).where(User.email == email).with_for_update())
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            return None
        await session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        session.add(
            PasswordResetToken(user_id=user.id, token_hash=token_hash, expires_at=now + ttl)
        )
        return IssuedReset(email=user.email, full_name=user.full_name, token=token)


def _usable(row: PasswordResetToken | None, now: datetime) -> bool:
    return row is not None and row.used_at is None and now < row.expires_at


async def reset_password(
    session: AsyncSession, *, token: str, new_password: str, clock: Callable[[], datetime]
) -> None:
    """Set the new password and sign the account out everywhere. Raises ``invalid_reset_link``."""
    token_hash = hash_reset_token(token)
    if token_hash is None:
        raise invalid_reset_link()  # Not a token we issued: no database access.
    lookup = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)

    # Checked before hashing, so a dead link does not cost a password hash.
    async with session.begin():
        found = (await session.execute(lookup)).scalar_one_or_none()
        if not _usable(found, clock()):
            raise invalid_reset_link()
    # Hashing takes about 100 ms of CPU: never with a transaction open.
    password_hash = await hash_password(new_password)

    async with session.begin():
        now = clock()
        # Locked and checked again: of two requests with the same link only one gets through.
        # populate_existing: the row read above is still in the session, and without it that
        # stale copy (link unused) would be returned instead of the one just locked.
        row = (
            await session.execute(
                lookup.with_for_update().execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if row is None or not _usable(row, now):
            raise invalid_reset_link()
        user = (
            await session.execute(
                select(User)
                .where(User.id == row.user_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        if user.status != "ACTIVE":
            raise invalid_reset_link()
        user.password_hash = password_hash
        if user.email_verified_at is None:
            # The reset link reached the mailbox: that proves it too (DEC-33).
            user.email_verified_at = now
        await session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
