"""Verify a user's Bearer token with Identity GET /api/v1/users/me.

The token is opaque to Order: Identity checks it and reports id, role and status from its
database on every call, so a disabled account or a role change applies at once (IDN-06).
Nothing is cached. Identity headers from the client (X-User-Id, X-Role) are never read.
"""

from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, ValidationError

from commerce_backend_common.errors import ServiceError
from commerce_order.domain.enums import ActorRole
from commerce_order.domain.transitions import Actor

USERS_ME_PATH = "/api/v1/users/me"


class _Principal(BaseModel):
    id: UUID
    email: str | None = Field(default=None, max_length=320)
    # Shortened onto the reviews the user writes; anything odd just leaves it out.
    full_name: object = Field(default=None, alias="fullName")
    role: Literal["ADMIN", "CUSTOMER"]
    status: Literal["ACTIVE", "DISABLED"]
    # DEC-33. Required: an Identity that does not say is not trusted to have checked.
    email_verified: bool = Field(alias="emailVerified", strict=True)


def _unavailable() -> ServiceError:
    return ServiceError(503, "AUTH_UNAVAILABLE", "Token verification is unavailable")


class IdentityTokenVerifier:
    """A ``TokenVerifier`` backed by Identity. ``client`` is owned by the app lifespan."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def __call__(self, token: str) -> Actor:
        if not token.strip():
            raise ServiceError(401, "AUTH_INVALID", "Authentication required")
        try:
            response = await self._client.get(
                USERS_ME_PATH, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.HTTPError as exc:
            raise _unavailable() from exc
        if response.status_code == 401:
            raise ServiceError(401, "AUTH_INVALID", "Authentication required")
        if response.status_code != 200:
            # Redirects are not followed; any other answer means Identity cannot vouch.
            raise _unavailable()
        try:
            principal = _Principal.model_validate_json(response.content)
        except ValidationError as exc:
            raise _unavailable() from exc
        if principal.status != "ACTIVE":
            raise ServiceError(403, "FORBIDDEN", "Permission denied")
        name = principal.full_name
        full_name = name if isinstance(name, str) and 0 < len(name) <= 150 else None
        return Actor(
            principal.id,
            ActorRole(principal.role),
            principal.email,
            full_name,
            email_verified=principal.email_verified,
        )
