"""Registration and login use cases.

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
from commerce_identity.access_tokens import AccessTokenService, IssuedAccessToken
from commerce_identity.models import RefreshSession, User
from commerce_identity.passwords import (
    hash_password,
    needs_rehash,
    verify_against_dummy,
    verify_password,
)
from commerce_identity.refresh_tokens import (
    family_expires_at,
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
    )


def _violated_constraint(error: IntegrityError) -> str | None:
    cause = getattr(error.orig, "__cause__", None)
    name = getattr(cause, "constraint_name", None)
    return name if isinstance(name, str) else None


async def register_user(
    session: AsyncSession, *, email: str, full_name: str, password: str
) -> UserView:
    """Create a CUSTOMER. ``email`` must already be normalized."""
    # Hash before touching the table, so a taken email costs the same time as a free one.
    password_hash = await hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
        role="CUSTOMER",
        status="ACTIVE",
    )
    try:
        async with session.begin():
            session.add(user)
            await session.flush()
    except IntegrityError as error:
        if _violated_constraint(error) == "uq_users_email":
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

    now = clock()
    refresh = new_refresh_token()
    family_ends = family_expires_at(now)
    idle_ends = idle_expires_at(now, family_ends)
    async with session.begin():
        if upgraded_hash is not None:
            # Guarded by the old hash: a password changed in the meantime is never overwritten.
            await session.execute(
                update(User)
                .where(User.id == user.id, User.password_hash == stored_hash)
                .values(password_hash=upgraded_hash)
            )
        session.add(
            RefreshSession(
                id=uuid4(),
                user_id=user.id,
                family_id=uuid4(),
                token_hash=refresh.token_hash,
                expires_at=idle_ends,
                family_expires_at=family_ends,
                user_agent=user_agent[:MAX_USER_AGENT_LENGTH] if user_agent else None,
            )
        )
    return LoginResult(
        user=user,
        access_token=access_tokens.issue(user.id),
        refresh_token=refresh.token,
        refresh_expires_at=idle_ends,
    )
