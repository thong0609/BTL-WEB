"""Fixed Order routes; identity is verified by Order, not forged headers."""

from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Request
from starlette.responses import JSONResponse, Response

from commerce_backend_common.errors import ServiceError

router = APIRouter(prefix="/api/v1")


async def _forward(
    request: Request,
    path: str,
    *,
    admin_list: bool = False,
    queries: bool = True,
    allowed_queries: frozenset[str] | None = None,
    public: bool = False,
) -> Response:
    """public: anyone may read it (reviews); no token is asked for or passed on."""
    headers = {"X-Request-Id": request.state.request_id}
    if not public:
        authorization = request.headers.get("authorization", "")
        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise ServiceError(401, "AUTH_INVALID", "Authentication required")
        headers["Authorization"] = authorization
    if key := request.headers.get("Idempotency-Key"):
        headers["Idempotency-Key"] = key
    content: bytes | None = None
    if request.method in {"POST", "PATCH", "PUT"}:
        content_type = (
            request.headers.get("content-type", "application/json").split(";", 1)[0].strip().lower()
        )
        if content_type != "application/json":
            raise ServiceError(400, "VALIDATION_ERROR", "Expected a JSON request body")
        headers["Content-Type"] = "application/json"
        content = await request.body()
    allowed = {"page", "pageSize", "status"} if queries else set()
    if admin_list:
        allowed.update({"q", "attention"})
    if allowed_queries is not None:
        allowed = set(allowed_queries)
    params = [(key, value) for key, value in request.query_params.multi_items() if key in allowed]
    client: httpx.AsyncClient = request.app.state.order_client
    try:
        upstream = await client.request(
            request.method, path, headers=headers, params=urlencode(params), content=content
        )
    except httpx.TimeoutException as exc:
        # The request may still commit (e.g. an order being placed): say "unknown", not "busy",
        # so the client retries with the same Idempotency-Key instead of starting over.
        raise ServiceError(
            504, "UPSTREAM_TIMEOUT", "Order did not answer in time; the request may still complete"
        ) from exc
    except httpx.RequestError as exc:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order service is unavailable") from exc
    if upstream.status_code not in {200, 201, 202, 204, 400, 401, 403, 404, 409, 429, 500, 503}:
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Unexpected Order response")
    if upstream.status_code == 204:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    try:
        body = upstream.json()
    except ValueError as exc:
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Order response") from exc
    if not isinstance(body, dict):
        raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Order response")
    if upstream.status_code >= 400:
        if not isinstance(body.get("code"), str) or not isinstance(body.get("message"), str):
            raise ServiceError(502, "UPSTREAM_INVALID_RESPONSE", "Invalid Order error response")
        body = {key: value for key, value in body.items() if key in {"code", "message", "details"}}
        body["requestId"] = request.state.request_id
    # Public reads keep Order's short caching; everything else is private.
    cache = upstream.headers.get("cache-control", "") if public else ""
    if not (public and upstream.status_code == 200 and cache.startswith("public")):
        cache = "no-store"
    return JSONResponse(body, status_code=upstream.status_code, headers={"Cache-Control": cache})


# Finding an order without signing in (DEC-32): no token is forwarded.
@router.post("/order-lookup")
async def order_lookup(request: Request) -> Response:
    return await _forward(request, "/api/v1/order-lookup", queries=False, public=True)


@router.post("/orders/quote")
async def order_quote(request: Request) -> Response:
    return await _forward(request, "/api/v1/orders/quote")


@router.post("/orders")
async def create_order(request: Request) -> Response:
    return await _forward(request, "/api/v1/orders")


@router.get("/orders")
async def orders(request: Request) -> Response:
    return await _forward(request, "/api/v1/orders")


@router.get("/orders/{id}")
async def order_detail(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/orders/{id}")


@router.get("/admin/orders")
async def admin_orders(request: Request) -> Response:
    return await _forward(request, "/api/v1/admin/orders", admin_list=True)


@router.get("/admin/orders/summary")
async def admin_order_counts(request: Request) -> Response:
    return await _forward(request, "/api/v1/admin/orders/summary", queries=False)


@router.get("/admin/orders/{id}")
async def admin_order_detail(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/admin/orders/{id}")


@router.post("/orders/{id}/cancel")
async def cancel_order(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/orders/{id}/cancel")


@router.get("/admin/coupons")
async def admin_coupons(request: Request) -> Response:
    return await _forward(request, "/api/v1/admin/coupons", queries=False)


@router.post("/admin/coupons")
async def admin_create_coupon(request: Request) -> Response:
    return await _forward(request, "/api/v1/admin/coupons", queries=False)


@router.patch("/admin/coupons/{id}")
async def admin_update_coupon(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/admin/coupons/{id}", queries=False)


@router.post("/admin/orders/{id}/{action}")
async def admin_order_action(
    id: UUID,
    action: Literal["confirm", "cancel", "dispatch", "complete", "exceptions"],
    request: Request,
) -> Response:
    return await _forward(request, f"/api/v1/admin/orders/{id}/{action}")


@router.get("/best-sellers")
async def best_sellers(request: Request) -> Response:
    return await _forward(
        request, "/api/v1/best-sellers", allowed_queries=frozenset({"limit"}), public=True
    )


@router.get("/products/{id}/bought-together")
async def bought_together(id: UUID, request: Request) -> Response:
    return await _forward(
        request,
        f"/api/v1/products/{id}/bought-together",
        allowed_queries=frozenset({"limit"}),
        public=True,
    )


@router.get("/admin/reports/revenue")
async def admin_revenue_report(request: Request) -> Response:
    return await _forward(
        request,
        "/api/v1/admin/reports/revenue",
        allowed_queries=frozenset({"from", "to", "groupBy"}),
    )


# Product reviews (DEC-25): reading is public, writing is the customer's, hiding the admin's.
REVIEW_PAGE = frozenset({"page", "pageSize"})


@router.get("/products/{id}/reviews")
async def product_reviews(id: UUID, request: Request) -> Response:
    return await _forward(
        request, f"/api/v1/products/{id}/reviews", allowed_queries=REVIEW_PAGE, public=True
    )


@router.get("/reviews/summary")
async def rating_summaries(request: Request) -> Response:
    return await _forward(
        request, "/api/v1/reviews/summary", allowed_queries=frozenset({"productId"}), public=True
    )


@router.get("/products/{id}/reviews/mine")
async def my_review(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/products/{id}/reviews/mine", queries=False)


@router.put("/products/{id}/reviews/mine")
async def write_review(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/products/{id}/reviews/mine", queries=False)


@router.delete("/products/{id}/reviews/mine")
async def delete_review(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/products/{id}/reviews/mine", queries=False)


@router.get("/admin/reviews")
async def admin_reviews(request: Request) -> Response:
    return await _forward(
        request,
        "/api/v1/admin/reviews",
        allowed_queries=frozenset({"page", "pageSize", "hidden", "productId"}),
    )


@router.patch("/admin/reviews/{id}")
async def admin_moderate_review(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/admin/reviews/{id}", queries=False)


# Product questions (DEC-31): answered ones are public, asking is the customer's, answering
# and hiding the admin's.
@router.get("/products/{id}/questions")
async def product_questions(id: UUID, request: Request) -> Response:
    return await _forward(
        request, f"/api/v1/products/{id}/questions", allowed_queries=REVIEW_PAGE, public=True
    )


@router.get("/products/{id}/questions/mine")
async def my_questions(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/products/{id}/questions/mine", queries=False)


@router.post("/products/{id}/questions/mine")
async def ask_question(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/products/{id}/questions/mine", queries=False)


@router.get("/admin/questions")
async def admin_questions(request: Request) -> Response:
    return await _forward(
        request,
        "/api/v1/admin/questions",
        allowed_queries=frozenset({"page", "pageSize", "state", "productId"}),
    )


@router.put("/admin/questions/{id}/answer")
async def admin_answer_question(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/admin/questions/{id}/answer", queries=False)


@router.patch("/admin/questions/{id}")
async def admin_moderate_question(id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/admin/questions/{id}", queries=False)
