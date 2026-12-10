"""Identity verification for ADMIN routes, service bearer check for internal routes and
Inventory availability lookups for product pages."""

import secrets
from collections.abc import Sequence
from typing import Annotated, Literal
from uuid import UUID

import httpx
import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, ValidationError

from commerce_backend_common.errors import ServiceError
from commerce_catalog.schemas import AvailabilityStatus, ProductOut
from commerce_catalog.settings import Settings

log = structlog.get_logger()

bearer = HTTPBearer(auto_error=False)


class Principal(BaseModel):
    id: UUID
    role: Literal["ADMIN", "CUSTOMER"]
    status: Literal["ACTIVE", "DISABLED"]


def unavailable() -> ServiceError:
    return ServiceError(503, "DEPENDENCY_UNAVAILABLE", "A required service is unavailable")


async def require_admin(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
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
        raise unavailable() from exc
    if response.status_code == 401:
        raise ServiceError(401, "AUTH_INVALID", "A valid bearer token is required")
    if response.status_code == 403:
        raise ServiceError(403, "FORBIDDEN", "Administrator access is required")
    if response.status_code != 200:
        raise unavailable()
    try:
        principal = Principal.model_validate_json(response.content)
    except ValidationError as exc:
        raise unavailable() from exc
    if principal.status != "ACTIVE" or principal.role != "ADMIN":
        raise ServiceError(403, "FORBIDDEN", "Administrator access is required")
    return principal


async def require_internal_service(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    if credentials is None or not credentials.credentials.strip():
        raise ServiceError(401, "AUTH_INVALID", "A valid service bearer token is required")
    settings: Settings = request.app.state.settings
    expected = settings.catalog_service_token
    if expected is None or not expected.get_secret_value().strip():
        raise unavailable()
    if not secrets.compare_digest(credentials.credentials, expected.get_secret_value()):
        raise ServiceError(403, "FORBIDDEN", "Caller is not allowed to access this endpoint")


# Inventory's /internal/availability/batch accepts at most 50 product IDs per call.
AVAILABILITY_BATCH = 50


class _Availability(BaseModel):
    product_id: UUID = Field(alias="productId")
    stocked: bool
    available_quantity: int = Field(alias="availableQuantity")


class _AvailabilityBatch(BaseModel):
    items: list[_Availability]


async def fetch_availability(
    request: Request, product_ids: Sequence[UUID]
) -> dict[UUID, AvailabilityStatus]:
    """Sellable state per product from Inventory; missing entries mean UNKNOWN.

    Availability is decoration on catalog pages, never a reason to fail them: an
    unconfigured token, a slow or failing Inventory or a malformed answer all leave the
    products UNKNOWN. A product Inventory has not stocked yet is UNKNOWN too; Order still
    checks stock when the order is placed.
    """
    settings: Settings = request.app.state.settings
    token = settings.inventory_service_token
    ids = list(dict.fromkeys(product_ids))
    if not ids or token is None or not token.get_secret_value().strip():
        return {}
    client: httpx.AsyncClient = request.app.state.inventory_client
    found: dict[UUID, AvailabilityStatus] = {}
    for start in range(0, len(ids), AVAILABILITY_BATCH):
        chunk = ids[start : start + AVAILABILITY_BATCH]
        try:
            response = await client.post(
                "/internal/availability/batch",
                json={"productIds": [str(product_id) for product_id in chunk]},
                headers={
                    "Authorization": f"Bearer {token.get_secret_value()}",
                    "X-Request-Id": request.state.request_id,
                },
                timeout=settings.availability_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            log.warning("availability_unavailable", error=type(exc).__name__)
            return found
        if response.status_code != 200:
            log.warning("availability_unavailable", status=response.status_code)
            return found
        try:
            batch = _AvailabilityBatch.model_validate_json(response.content)
        except ValidationError:
            log.warning("availability_unavailable", error="malformed_response")
            return found
        wanted = set(chunk)
        for item in batch.items:
            if item.product_id in wanted and item.stocked:
                found[item.product_id] = (
                    "IN_STOCK" if item.available_quantity > 0 else "OUT_OF_STOCK"
                )
    return found


async def with_availability(request: Request, products: list[ProductOut]) -> list[ProductOut]:
    found = await fetch_availability(request, [product.id for product in products])
    return [
        product.model_copy(update={"availability": found.get(product.id, "UNKNOWN")})
        for product in products
    ]
