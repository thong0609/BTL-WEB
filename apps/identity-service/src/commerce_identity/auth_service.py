"""Registration, login, refresh, logout and profile use cases.

Each database step runs in its own short transaction. Hashing a password takes
roughly 100 ms of CPU, so it always happens with no transaction (and no pooled
connection) held open.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import (
    AccessTokenService,
    InvalidAccessTokenError,
    IssuedAccessToken,
)
from commerce_identity.models import RefreshSession, User
from commerce_identity.passwords import (
    hash_password,
    needs_rehash,
    verify_against_dummy,
    verify_password,
)
from commerce_identity.refresh_tokens import (
    MalformedRefreshTokenError,
    NewRefreshToken,
    family_expires_at,
    hash_refresh_token,
    idle_expires_at,
    new_refresh_token,
)

MAX_USER_AGENT_LENGTH = 512


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class UserView:
    id: UUID
    email: str
    full_name: str
    role: str
    status: str
    email_verified: bool = False
    privacy_policy_version: str | None = None


@dataclass(frozen=True)
class LoginResult:
    user: UserView
    access_token: IssuedAccessToken
    refresh_token: str = field(repr=False)
    refresh_expires_at: datetime


def _view(user: User) -> UserView:
    return UserView(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        email_verified=user.email_verified_at is not None,
        privacy_policy_version=user.privacy_policy_version,
    )


def _stored_user_agent(user_agent: str | None) -> str | None:
    return user_agent[:MAX_USER_AGENT_LENGTH] if user_agent else None


def violated_constraint(error: IntegrityError) -> str | None:
    cause = getattr(error.orig, "__cause__", None)
    name = getattr(cause, "constraint_name", None)
    return name if isinstance(name, str) else None


def open_session_family(
    session: AsyncSession, *, user_id: UUID, user_agent: str | None, now: datetime
) -> tuple[str, datetime]:
    """Add the first refresh token of a new family to ``session``.

    Returns the token (only its hash is stored) and the end of its idle period. The caller
    owns the transaction.
    """
    refresh = new_refresh_token()
    family_ends = family_expires_at(now)
    idle_ends = idle_expires_at(now, family_ends)
    session.add(
        RefreshSession(
            id=uuid4(),
            user_id=user_id,
            family_id=uuid4(),
            token_hash=refresh.token_hash,
            expires_at=idle_ends,
            family_expires_at=family_ends,
            user_agent=_stored_user_agent(user_agent),
        )
    )
    return refresh.token, idle_ends


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    policy_version: str,
) -> UserView:
    """Create a CUSTOMER who agreed to ``policy_version``. ``email`` must be normalized."""
    # Hash before touching the table, so a taken email costs the same time as a free one.
    password_hash = await hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
        role="CUSTOMER",
        status="ACTIVE",
        email_verified_at=None,
        privacy_consent_at=datetime.now(UTC),
        privacy_policy_version=policy_version,
    )
    try:
        async with session.begin():
            session.add(user)
            await session.flush()
    except IntegrityError as error:
        if violated_constraint(error) == "uq_users_email":
            raise ServiceError(409, "CONFLICT", "Email is already registered") from error
        raise
    return _view(user)


async def create_admin_user(
    session: AsyncSession, *, email: str, full_name: str, password: str
) -> UserView:
    """Create an ADMIN. Only the one-off command line tool calls this.

    It is deliberately not ``register_user`` with a ``role`` argument: nothing reachable
    over HTTP can name a role (UC-ID-01). An email that already has an account, whatever
    its role, is refused and left untouched: no account is ever promoted. ``email`` must
    already be normalized.
    """
    password_hash = await hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
        role="ADMIN",
        status="ACTIVE",
        # Whoever runs the tool owns the mailbox they typed (DEC-33).
        email_verified_at=datetime.now(UTC),
    )
    try:
        async with session.begin():
            session.add(user)
            await session.flush()
    except IntegrityError as error:
        if violated_constraint(error) == "uq_users_email":
            raise ServiceError(409, "CONFLICT", "Email is already registered") from error
        raise
    return _view(user)


def _invalid_credentials() -> ServiceError:
    return ServiceError(401, "AUTH_INVALID", "Invalid email or password")


async def login_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    user_agent: str | None,
    access_tokens: AccessTokenService,
    clock: Callable[[], datetime] = _utc_now,
) -> LoginResult:
    """Check the password, then open a new refresh-token family. ``email`` is normalized."""
    async with session.begin():
        found = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
    if found is None or found.password_hash is None:
        # Same hashing cost as a real check. The DB lookup above is not equalized.
        await verify_against_dummy(password)
        raise _invalid_credentials()
    user = _view(found)
    stored_hash = found.password_hash

    if not await verify_password(password=password, password_hash=stored_hash):
        raise _invalid_credentials()
    # Only a caller who proved the password learns the account is disabled.
    if user.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "This account cannot sign in")
    upgraded_hash = await hash_password(password) if needs_rehash(stored_hash) else None

    async with session.begin():
        if upgraded_hash is not None:
            # Guarded by the old hash: a password changed in the meantime is never overwritten.
            await session.execute(
                update(User)
                .where(User.id == user.id, User.password_hash == stored_hash)
                .values(password_hash=upgraded_hash)
            )
        refresh_token, idle_ends = open_session_family(
            session, user_id=user.id, user_agent=user_agent, now=clock()
        )
    return LoginResult(
        user=user,
        access_token=access_tokens.issue(user.id),
        refresh_token=refresh_token,
        refresh_expires_at=idle_ends,
    )


def _invalid_session() -> ServiceError:
    return ServiceError(401, "AUTH_INVALID", "Invalid session")


async def _revoke_family(session: AsyncSession, family_id: UUID, now: datetime) -> None:
    """Revoke every token of the family that is still valid. Keeps the history."""
    await session.execute(
        update(RefreshSession)
        .where(RefreshSession.family_id == family_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def refresh_session(
    session: AsyncSession,
    *,
    token: str | None,
    user_agent: str | None,
    access_tokens: AccessTokenService,
    clock: Callable[[], datetime] = _utc_now,
) -> LoginResult:
    """Exchange a refresh token for a new Access Token and a new refresh token.

    The whole rotation is one transaction that holds a row lock on the presented token, so
    two requests carrying the same token are serialized: the first rotates it, the second
    then finds it revoked-and-replaced and is treated as reuse (there is no grace window).
    A failure that must leave a change behind (revoking a family) is raised only after the
    transaction has committed, otherwise the change would be rolled back with it.
    """
    if token is None:
        raise _invalid_session()  # No cookie: no database access.
    try:
        token_hash = hash_refresh_token(token)
    except MalformedRefreshTokenError:
        raise _invalid_session() from None  # Not a token we issued: no database access.

    now = clock()
    outcome: ServiceError | tuple[User, NewRefreshToken, datetime]
    async with session.begin():
        current = (
            await session.execute(
                select(RefreshSession)
                .where(RefreshSession.token_hash == token_hash)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if current is None:
            outcome = _invalid_session()
        elif current.revoked_at is not None:
            if current.replaced_by_id is not None:
                # A rotated-away token came back: assume it was stolen, end the session.
                await _revoke_family(session, current.family_id, now)
            outcome = _invalid_session()
        elif now >= current.expires_at:
            # The database guarantees expires_at <= family_expires_at, so this also covers the
            # absolute 30-day limit.
            outcome = ServiceError(401, "SESSION_EXPIRED", "Session expired")
        else:
            user = (
                await session.execute(select(User).where(User.id == current.user_id))
            ).scalar_one()
            if user.status != "ACTIVE":
                await _revoke_family(session, current.family_id, now)
                outcome = _invalid_session()
            else:
                issued = new_refresh_token()
                idle_ends = idle_expires_at(now, current.family_expires_at)
                new_id = uuid4()
                # Revoke first: at most one unrevoked token may exist per family.
                current.revoked_at = now
                await session.flush()
                session.add(
                    RefreshSession(
                        id=new_id,
                        user_id=current.user_id,
                        family_id=current.family_id,
                        token_hash=issued.token_hash,
                        expires_at=idle_ends,
                        family_expires_at=current.family_expires_at,
                        user_agent=_stored_user_agent(user_agent),
                    )
                )
                await session.flush()
                current.replaced_by_id = new_id
                outcome = (user, issued, idle_ends)
    if isinstance(outcome, ServiceError):
        raise outcome
    user, issued, idle_ends = outcome
    return LoginResult(
        user=_view(user),
        access_token=access_tokens.issue(user.id),
        refresh_token=issued.token,
        refresh_expires_at=idle_ends,
    )


async def logout_session(
    session: AsyncSession, *, token: str | None, clock: Callable[[], datetime] = _utc_now
) -> None:
    """Revoke the whole family of the presented refresh token. Always succeeds.

    A missing, malformed or unknown token changes nothing and is not reported, so logout
    cannot be used to test which tokens exist. The row is locked first and the family is
    revoked by a second statement: that statement then also sees a token that a refresh
    running at the same moment has just created.
    """
    if token is None:
        return
    try:
        token_hash = hash_refresh_token(token)
    except MalformedRefreshTokenError:
        return
    async with session.begin():
        found = (
            await session.execute(
                select(RefreshSession.family_id)
                .where(RefreshSession.token_hash == token_hash)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if found is not None:
            await _revoke_family(session, found, clock())


async def record_privacy_consent(
    session: AsyncSession, *, user_id: UUID, policy_version: str, clock: Callable[[], datetime]
) -> None:
    """The signed-in owner agrees to ``policy_version`` (DEC-35); a newer agreement replaces it."""
    async with session.begin():
        await session.execute(
            update(User)
            .where(User.id == user_id)
            .values(privacy_consent_at=clock(), privacy_policy_version=policy_version)
        )


async def get_current_user(
    session: AsyncSession, *, authorization: str | None, access_tokens: AccessTokenService
) -> UserView:
    """The user behind a ``Bearer`` Access Token.

    A DISABLED user is returned with ``status`` set, not refused: callers such as
    Inventory read ``status`` and decide for themselves. A token whose user no longer
    exists is rejected like any invalid token.
    """
    scheme, _, credentials = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not credentials:
        raise ServiceError(401, "AUTH_INVALID", "Invalid access token")
    try:
        claims = access_tokens.verify(credentials)
    except InvalidAccessTokenError:
        raise ServiceError(401, "AUTH_INVALID", "Invalid access token") from None
    async with session.begin():
        found = (
            await session.execute(select(User).where(User.id == claims.user_id))
        ).scalar_one_or_none()
    if found is None:
        raise ServiceError(401, "AUTH_INVALID", "Invalid access token")
    return _view(found)
