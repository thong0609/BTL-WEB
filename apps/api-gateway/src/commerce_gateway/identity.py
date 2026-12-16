"""Fixed Identity routes (DEC-15): cookies, 204, redirects and the HTML callback page.

The browser sees one origin through the Next rewrite, so login, refresh and the Google flow
go through here. Unlike the JSON-only routes of the other services, this forward keeps the
refresh and Google cookies in both directions, lets 204 and 302 through, and returns the
popup result page as HTML. Nothing is stored here, and identity headers sent by the client
(X-User-Id, X-Role, ...) are never forwarded: Identity decides from the token and cookies.
"""

import json
from typing import Final
from uuid import UUID

import httpx
from fastapi import APIRouter, Request
from starlette.responses import Response

from commerce_backend_common.errors import ServiceError

router = APIRouter(prefix="/api/v1")

# Only Identity's own cookies travel upstream; other cookies of the site stay in the browser.
IDENTITY_COOKIES: Final = frozenset(
    {"refreshToken", "googleOAuth", "googleLinkTicket", "loginDevice"}
)
# Repeated values are kept: Identity refuses a request with two Origin or Referer headers.
REQUEST_HEADERS: Final = ("authorization", "origin", "referer", "user-agent")
RESPONSE_HEADERS: Final = (
    "cache-control",
    "content-security-policy",
    "referrer-policy",
    "retry-after",
    "x-content-type-options",
)
ALLOWED_STATUS: Final = frozenset({200, 201, 202, 204, 302, 400, 401, 403, 404, 409, 429, 503})
# /auth/google/start sends the browser to Google; everything else stays on this site.
GOOGLE_AUTHORIZATION_PREFIX: Final = "https://accounts.google.com/"
MAX_COOKIE_HEADER_BYTES: Final = 8192


def _invalid(message: str) -> ServiceError:
    return ServiceError(502, "UPSTREAM_INVALID_RESPONSE", message)


def _identity_cookies(request: Request) -> str | None:
    raw = request.headers.get("cookie")
    if not raw or len(raw) > MAX_COOKIE_HEADER_BYTES:
        return None
    kept = []
    for part in raw.split(";"):
        name, separator, _ = part.strip().partition("=")
        if separator and name in IDENTITY_COOKIES:
            kept.append(part.strip())
    return "; ".join(kept) or None


def _safe_location(value: str | None, *, allow_google: bool) -> bool:
    if not value or any(ord(char) <= 32 or ord(char) == 127 for char in value):
        return False
    if allow_google and value.startswith(GOOGLE_AUTHORIZATION_PREFIX):
        return True
    # A path on this site only: "//host" or "/\host" would leave it.
    return value.startswith("/") and not value.startswith(("//", "/\\"))


def _media_type(upstream: httpx.Response) -> str:
    value: str = upstream.headers.get("content-type", "")
    return value.split(";", 1)[0].strip().lower()


async def _forward(
    request: Request,
    path: str,
    *,
    query: frozenset[str] = frozenset(),
    html: bool = False,
    google_redirect: bool = False,
) -> Response:
    headers: list[tuple[str, str]] = [("X-Request-Id", request.state.request_id)]
    for name in REQUEST_HEADERS:
        headers.extend((name, value) for value in request.headers.getlist(name))
    if cookie := _identity_cookies(request):
        headers.append(("Cookie", cookie))
    content: bytes | None = None
    if request.method in {"POST", "PATCH"}:
        body = await request.body()
        if body:
            content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
            if content_type.lower() != "application/json":
                raise ServiceError(400, "VALIDATION_ERROR", "Expected a JSON request body")
            headers.append(("Content-Type", "application/json"))
            content = body
    params: list[tuple[str, str | int | float | bool | None]] = [
        (key, value) for key, value in request.query_params.multi_items() if key in query
    ]
    client: httpx.AsyncClient = request.app.state.identity_client
    try:
        upstream = await client.request(
            request.method, path, headers=headers, params=params, content=content
        )
    except httpx.RequestError as exc:
        raise ServiceError(
            503, "DEPENDENCY_UNAVAILABLE", "Identity service is unavailable"
        ) from exc

    status = upstream.status_code
    if status not in ALLOWED_STATUS:
        raise _invalid("Unexpected Identity response")
    media_type = _media_type(upstream)
    payload = upstream.content
    if status == 302:
        if not _safe_location(upstream.headers.get("location"), allow_google=google_redirect):
            raise _invalid("Unexpected Identity redirect")
        payload = b""
    elif status in {202, 204}:
        # 202 is the forgotten-password answer: accepted, nothing to say.
        payload = b""
    elif html and status == 200 and media_type == "text/html":
        pass
    elif media_type == "application/json":
        try:
            parsed = json.loads(payload)
        except ValueError as exc:
            raise _invalid("Invalid Identity response") from exc
        if not isinstance(parsed, dict):
            raise _invalid("Invalid Identity response")
        if status >= 400:
            if not isinstance(parsed.get("code"), str) or not isinstance(
                parsed.get("message"), str
            ):
                raise _invalid("Invalid Identity error response")
            parsed = {
                key: value for key, value in parsed.items() if key in {"code", "message", "details"}
            }
            parsed["requestId"] = request.state.request_id
            payload = json.dumps(parsed, ensure_ascii=False, separators=(",", ":")).encode()
    else:
        raise _invalid("Invalid Identity response")

    response = Response(content=payload, status_code=status)
    if payload:
        response.headers["Content-Type"] = (
            "text/html; charset=utf-8" if media_type == "text/html" else "application/json"
        )
    if status == 302:
        response.headers["Location"] = upstream.headers["location"]
    for name in RESPONSE_HEADERS:
        if value := upstream.headers.get(name):
            response.headers[name] = value
    response.headers.setdefault("cache-control", "no-store")
    # Several cookies at once (set the session, delete the Google cookies) must all arrive.
    for value in upstream.headers.get_list("set-cookie"):
        response.headers.append("set-cookie", value)
    return response


@router.post("/auth/register")
async def register(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/register")


@router.post("/auth/login")
async def login(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/login")


@router.post("/auth/password/forgot")
async def forgot_password(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/password/forgot")


@router.post("/auth/password/reset")
async def reset_password(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/password/reset")


@router.post("/auth/email/verify")
async def email_verify(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/email/verify")


@router.post("/users/me/email-verification")
async def resend_verification(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me/email-verification")


@router.post("/users/me/privacy-consent")
async def privacy_consent(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me/privacy-consent")


@router.post("/admin/users/email-verification")
async def admin_mark_verified(request: Request) -> Response:
    return await _forward(request, "/api/v1/admin/users/email-verification")


@router.post("/auth/refresh")
async def refresh(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/refresh")


@router.post("/auth/logout")
async def logout(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/logout")


@router.get("/users/me")
async def me(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me")


@router.get("/users/me/identities")
async def identities(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me/identities")


@router.get("/users/me/addresses")
async def my_addresses(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me/addresses")


@router.post("/users/me/addresses")
async def add_my_address(request: Request) -> Response:
    return await _forward(request, "/api/v1/users/me/addresses")


@router.patch("/users/me/addresses/{address_id}")
async def update_my_address(address_id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/users/me/addresses/{address_id}")


@router.delete("/users/me/addresses/{address_id}")
async def delete_my_address(address_id: UUID, request: Request) -> Response:
    return await _forward(request, f"/api/v1/users/me/addresses/{address_id}")


@router.get("/auth/google/start")
async def google_start(request: Request) -> Response:
    return await _forward(
        request,
        "/api/v1/auth/google/start",
        query=frozenset({"intent", "display"}),
        google_redirect=True,
    )


@router.get("/auth/google/callback")
async def google_callback(request: Request) -> Response:
    return await _forward(
        request,
        "/api/v1/auth/google/callback",
        query=frozenset({"code", "state", "error"}),
        html=True,
    )


@router.post("/auth/google/link/begin")
async def google_link_begin(request: Request) -> Response:
    return await _forward(request, "/api/v1/auth/google/link/begin")
