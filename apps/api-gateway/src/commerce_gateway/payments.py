"""Forward payment reads to payment-service; Identity verifies the customer on the upstream."""

import httpx
from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from commerce_backend_common.errors import ServiceError

router = APIRouter(prefix="/api/v1")


async def _forward(request: Request, path: str) -> JSONResponse:
    authorization = request.headers.get("authorization", "")
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise ServiceError(401, "AUTH_INVALID", "Authentication required")
    headers = {"Authorization": authorization, "X-Request-Id": request.state.request_id}
    client: httpx.AsyncClient = request.app.state.payment_client
    try:
        upstream = await client.get(path, headers=headers)
    except httpx.TimeoutException as exc:
        raise ServiceError(
            504, "UPSTREAM_TIMEOUT", "Payment service did not answer in time"
        ) from exc
    except httpx.RequestError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Payment service is unavailable") from exc
    if upstream.status_code not in {200, 401, 403, 404, 503}:
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Unexpected Payment response")
    try:
        body = upstream.json()
    except ValueError as exc:
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Payment response") from exc
    if not isinstance(body, dict):
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Payment response")
    if upstream.status_code >= 400:
        if not isinstance(body.get("code"), str) or not isinstance(body.get("message"), str):
            raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Payment error response")
        body = {key: value for key, value in body.items() if key in {"code", "message", "details"}}
        body["requestId"] = request.state.request_id
    return JSONResponse(
        body, status_code=upstream.status_code, headers={"Cache-Control": "no-store"}
    )


@router.get("/payments/{payment_id}")
async def get_payment(payment_id: str, request: Request) -> JSONResponse:
    return await _forward(request, f"/api/v1/payments/{payment_id}")

