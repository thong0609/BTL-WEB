"""Caller authentication: Identity verifies users, a bearer credential verifies Order.

Identity headers sent by the caller (X-User-Id, X-User-Role, X-Customer-Id) are never
trusted. User tokens are checked by Identity GET /api/v1/users/me, the same way
Inventory and Catalog do it.
"""

import secrets
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError

from commerce_backend_common.errors import ServiceError
from commerce_payment.settings import Settings

bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
DEMO_ENVIRONMENTS = frozenset({"dev", "test", "demo"})


class Principal(BaseModel):
    id: UUID
    role: Literal["ADMIN", "CUSTOMER"]
    status: Literal["ACTIVE", "DISABLED"]


def _unavailable() -> ServiceError:
    return ServiceError(503, "DEPENDENCY_UNAVAILABLE", "A required service is unavailable")


def _settings(request: Request) -> Settings:
    settings = request.app.state.settings
    assert isinstance(settings, Settings)
    return settings


async def current_user(request: Request, credentials: Credentials) -> Principal:
    if credentials is None or not credentials.credentials.strip():
        raise ServiceError(401, "AUTH_INVALID", "A valid bearer token is required")
    client: httpx.AsyncClient = request.app.state.identity_client
    try:
        response = await client.get(
            "/api/v1/users/me",
            headers={
                "Authorization": f"Bearer {credentials.credentials}",
                "X-Request-Id": request.state.request_id,
            },
        )
    except httpx.RequestError as exc:
        raise _unavailable() from exc
    if response.status_code == 401:
        raise ServiceError(401, "AUTH_INVALID", "A valid bearer token is required")
    if response.status_code == 403:
        raise ServiceError(403, "FORBIDDEN", "Permission denied")
    if response.status_code != 200:
        raise _unavailable()
    try:
        principal = Principal.model_validate_json(response.content)
    except ValidationError as exc:
        raise _unavailable() from exc
    if principal.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "Permission denied")
    return principal


async def require_demo_admin(request: Request, credentials: Credentials) -> Principal:
    # Outside demo environments the route does not exist; do not even call Identity.
    if _settings(request).app_env not in DEMO_ENVIRONMENTS:
        raise ServiceError(404, "NOT_FOUND", "Resource not found")
    principal = await current_user(request, credentials)
    if principal.role != "ADMIN":
        raise ServiceError(403, "FORBIDDEN", "Permission denied")
    return principal


async def require_internal(request: Request, credentials: Credentials) -> None:
    token = _settings(request).internal_service_token
    expected = token.get_secret_value().strip() if token is not None else ""
    if not expected:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Internal API is not configured")
    if credentials is None or not credentials.credentials.strip():
        raise ServiceError(401, "AUTH_INVALID", "A service bearer token is required")
    if not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
        raise ServiceError(403, "FORBIDDEN", "Permission denied")


CurrentUser = Annotated[Principal, Depends(current_user)]
DemoAdmin = Annotated[Principal, Depends(require_demo_admin)]
InternalCaller = Annotated[None, Depends(require_internal)]
