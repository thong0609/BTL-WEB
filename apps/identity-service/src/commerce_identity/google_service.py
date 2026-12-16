"""Use cases behind Google sign-in: log in or create, link, begin a link, list identities.

Google proves who the person is; the account stays ours. An email that already belongs to an
account is never merged into it by a Google login (IDN-03): the person has to sign in with the
password and link from there. Each database step is one short transaction. Password hashing
runs with no transaction open, like in ``auth_service``.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import AccessTokenService
from commerce_identity.auth_service import (
    UserView,
    get_current_user,
    open_session_family,
    violated_constraint,
)
from commerce_identity.emails import normalize_email
from commerce_identity.google_id_tokens import GoogleIdentity
from commerce_identity.google_oauth import (
    ACCOUNT_LINK_REQUIRED,
    GOOGLE_ALREADY_LINKED,
    GOOGLE_AUTH_FAILED,
    GOOGLE_EMAIL_MISMATCH,
    GOOGLE_IDENTITY_TAKEN,
)
from commerce_identity.models import User, UserIdentity
from commerce_identity.passwords import verify_against_dummy, verify_password
from commerce_identity.schemas import FULL_NAME_MAX_LENGTH
from commerce_identity.text_safety import has_unstorable_text, strip_unstorable_text

PROVIDER = "GOOGLE"
_UQ_USER_EMAIL = "uq_users_email"
_UQ_PROVIDER_SUBJECT = "uq_user_identities_provider_provider_subject"
_UQ_USER_PROVIDER = "uq_user_identities_user_id_provider"
# One retry covers the race of the same Google account arriving twice at once.
_SIGN_IN_ATTEMPTS = 2


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class GoogleResult:
    """Success is ``error is None``. ``refresh_token`` is set only when a session was opened
    (a login, not a link)."""

    error: str | None = None
    refresh_token: str | None = field(default=None, repr=False)
    refresh_expires_at: datetime | None = None


@dataclass(frozen=True)
class IdentitiesView:
    has_password: bool
    identities: list[tuple[str, str | None]]


def _full_name(name: str | None, email: str) -> str | None:
    """The claim ``name``, else the part of the email before ``@`` as Google wrote it (so the
    capitals are kept); trimmed, at most 150 characters."""
    for candidate in (name or "", email.partition("@")[0]):
        # Characters the database cannot store are dropped, not refused: the name is only a label.
        value = strip_unstorable_text(candidate).strip()[:FULL_NAME_MAX_LENGTH].strip()
        if value:
            return value
    return None


def _is_storable(identity: GoogleIdentity) -> bool:
    """``sub`` and the email go into the database as they are; the name is cleaned instead."""
    return not (has_unstorable_text(identity.subject) or has_unstorable_text(identity.email))


async def _user_by_id(session: AsyncSession, user_id: UUID) -> User | None:
    return (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()


async def sign_in_with_google(
    session: AsyncSession,
    *,
    identity: GoogleIdentity,
    user_agent: str | None,
    clock: Callable[[], datetime] = _utc_now,
) -> GoogleResult:
    """Log in the account linked to this Google ``sub``, or create one for a new email.

    An email that already has an account but no Google identity opens no session and
    changes nothing: ACCOUNT_LINK_REQUIRED. A DISABLED account gets the same generic
    GOOGLE_AUTH_FAILED as any other failure.
    """
    if not _is_storable(identity):
        return GoogleResult(error=GOOGLE_AUTH_FAILED)
    for _ in range(_SIGN_IN_ATTEMPTS):
        try:
            async with session.begin():
                linked = (
                    await session.execute(
                        select(UserIdentity).where(
                            UserIdentity.provider == PROVIDER,
                            UserIdentity.provider_subject == identity.subject,
                        )
                    )
                ).scalar_one_or_none()
                if linked is not None:
                    user = await _user_by_id(session, linked.user_id)
                    if user is None or user.status != "ACTIVE":
                        return GoogleResult(error=GOOGLE_AUTH_FAILED)
                    return _opened(session, user.id, user_agent, clock())

                try:
                    email = normalize_email(identity.email)
                except ValueError:
                    return GoogleResult(error=GOOGLE_AUTH_FAILED)
                taken = (
                    await session.execute(select(User.id).where(User.email == email))
                ).scalar_one_or_none()
                if taken is not None:
                    return GoogleResult(error=ACCOUNT_LINK_REQUIRED)
                full_name = _full_name(identity.name, identity.email)
                if full_name is None:
                    return GoogleResult(error=GOOGLE_AUTH_FAILED)
                user = User(
                    id=uuid4(),
                    email=email,
                    password_hash=None,
                    full_name=full_name,
                    role="CUSTOMER",
                    status="ACTIVE",
                    # Google said email_verified is true (DEC-33).
                    email_verified_at=clock(),
                )
                session.add(user)
                await session.flush()
                session.add(
                    UserIdentity(
                        id=uuid4(),
                        user_id=user.id,
                        provider=PROVIDER,
                        provider_subject=identity.subject,
                        provider_email=email,
                    )
                )
                await session.flush()
                return _opened(session, user.id, user_agent, clock())
        except IntegrityError as error:
            # The same Google account arrived twice at once and the other request won. Run
            # again: it now finds that identity (or, for a different account, the taken email).
            if violated_constraint(error) not in {_UQ_USER_EMAIL, _UQ_PROVIDER_SUBJECT}:
                raise
    return GoogleResult(error=GOOGLE_AUTH_FAILED)


def _opened(
    session: AsyncSession, user_id: UUID, user_agent: str | None, now: datetime
) -> GoogleResult:
    token, idle_ends = open_session_family(session, user_id=user_id, user_agent=user_agent, now=now)
    return GoogleResult(refresh_token=token, refresh_expires_at=idle_ends)


async def link_google(
    session: AsyncSession, *, identity: GoogleIdentity, user_id: UUID
) -> GoogleResult:
    """Attach this Google identity to ``user_id``. Opens no session: the user is signed in.

    Refused when the user already has a Google identity (the MVP allows one), when the
    ``sub`` belongs to someone else, or when the Google email is not the account's email.
    """
    if not _is_storable(identity):
        return GoogleResult(error=GOOGLE_AUTH_FAILED)
    try:
        email = normalize_email(identity.email)
    except ValueError:
        return GoogleResult(error=GOOGLE_AUTH_FAILED)
    try:
        async with session.begin():
            user = await _user_by_id(session, user_id)
            if user is None or user.status != "ACTIVE":
                return GoogleResult(error=GOOGLE_AUTH_FAILED)
            already = (
                await session.execute(
                    select(UserIdentity.id).where(
                        UserIdentity.user_id == user.id, UserIdentity.provider == PROVIDER
                    )
                )
            ).scalar_one_or_none()
            if already is not None:
                return GoogleResult(error=GOOGLE_ALREADY_LINKED)
            holder = (
                await session.execute(
                    select(UserIdentity.id).where(
                        UserIdentity.provider == PROVIDER,
                        UserIdentity.provider_subject == identity.subject,
                    )
                )
            ).scalar_one_or_none()
            if holder is not None:
                return GoogleResult(error=GOOGLE_IDENTITY_TAKEN)
            if email != user.email:
                return GoogleResult(error=GOOGLE_EMAIL_MISMATCH)
            if user.email_verified_at is None:
                # The same mailbox, and Google verified it (DEC-33).
                user.email_verified_at = datetime.now(UTC)
            session.add(
                UserIdentity(
                    id=uuid4(),
                    user_id=user.id,
                    provider=PROVIDER,
                    provider_subject=identity.subject,
                    provider_email=email,
                )
            )
            await session.flush()
    except IntegrityError as error:
        constraint = violated_constraint(error)
        if constraint == _UQ_PROVIDER_SUBJECT:
            return GoogleResult(error=GOOGLE_IDENTITY_TAKEN)
        if constraint == _UQ_USER_PROVIDER:
            return GoogleResult(error=GOOGLE_ALREADY_LINKED)
        raise
    return GoogleResult()


def _reauth_failed() -> ServiceError:
    return ServiceError(403, "REAUTH_FAILED", "Re-authentication failed")


async def begin_google_link(
    session: AsyncSession,
    *,
    authorization: str | None,
    password: str,
    access_tokens: AccessTokenService,
) -> UserView:
    """Authenticate the caller by Access Token and by the account password.

    The password is checked again on purpose: a stolen Access Token alone must not be enough
    to attach another Google account. An account with no password cannot pass this check.
    """
    user = await get_current_user(session, authorization=authorization, access_tokens=access_tokens)
    if user.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "This account cannot sign in")
    async with session.begin():
        password_hash = (
            await session.execute(select(User.password_hash).where(User.id == user.id))
        ).scalar_one_or_none()
    if password_hash is None:
        await verify_against_dummy(password)
        raise _reauth_failed()
    if not await verify_password(password=password, password_hash=password_hash):
        raise _reauth_failed()
    return user


async def list_identities(
    session: AsyncSession, *, authorization: str | None, access_tokens: AccessTokenService
) -> IdentitiesView:
    """Whether the caller has a password, and which external identities are linked."""
    user = await get_current_user(session, authorization=authorization, access_tokens=access_tokens)
    async with session.begin():
        password_hash = (
            await session.execute(select(User.password_hash).where(User.id == user.id))
        ).scalar_one_or_none()
        rows = (
            await session.execute(
                select(UserIdentity.provider, UserIdentity.provider_email)
                .where(UserIdentity.user_id == user.id)
                .order_by(UserIdentity.created_at, UserIdentity.id)
            )
        ).all()
    return IdentitiesView(
        has_password=password_hash is not None,
        identities=[(provider, email) for provider, email in rows],
    )
