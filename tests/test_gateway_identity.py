"""Gateway Identity routes (DEC-15): cookies, 204, redirects and HTML pass, nothing else."""

import asyncio
import base64
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_identity_auth_api import (  # noqa: F401
    PASSWORD,
    PEM,
    identity_database,
    make_settings,
    sql,
)

from commerce_gateway.main import create_app
from commerce_gateway.settings import Settings
from commerce_identity.main import create_app as create_identity
from commerce_identity.settings import Settings as IdentitySettings

ORIGIN = "http://localhost:3100"


def gateway(handler):
    seen: list[httpx.Request] = []

    def upstream(request):
        seen.append(request)
        return handler(request)

    app = create_app(Settings(_env_file=None), identity_transport=httpx.MockTransport(upstream))
    return app, seen


ROUTES = [
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/password/forgot"),
    ("POST", "/api/v1/auth/password/reset"),
    ("GET", "/api/v1/users/me"),
    ("GET", "/api/v1/users/me/identities"),
    ("GET", "/api/v1/users/me/addresses"),
    ("POST", "/api/v1/users/me/addresses"),
    ("PATCH", "/api/v1/users/me/addresses/10000000-0000-4000-8000-000000000001"),
    ("DELETE", "/api/v1/users/me/addresses/10000000-0000-4000-8000-000000000001"),
    ("GET", "/api/v1/auth/google/start"),
    ("GET", "/api/v1/auth/google/callback"),
    ("POST", "/api/v1/auth/google/link/begin"),
    ("POST", "/api/v1/auth/email/verify"),
    ("POST", "/api/v1/users/me/email-verification"),
    ("POST", "/api/v1/users/me/privacy-consent"),
    ("POST", "/api/v1/admin/users/email-verification"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_each_route_goes_to_the_same_identity_path(method, path):
    app, seen = gateway(lambda request: httpx.Response(200, json={"ok": True}))
    with TestClient(app) as client:
        response = client.request(method, path)
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert (seen[0].method, seen[0].url.path) == (method, path)
    assert (seen[0].url.host, seen[0].url.port) == ("127.0.0.1", 3001)
    assert app.state.identity_client.is_closed


def test_unknown_identity_paths_are_not_exposed():
    app, seen = gateway(lambda request: httpx.Response(200, json={}))
    with TestClient(app) as client:
        for method, path in [
            ("GET", "/api/v1/auth/login"),
            ("POST", "/api/v1/users/me"),
            ("GET", "/api/v1/users/someone-else"),
            ("GET", "/api/v1/auth/google/anything"),
        ]:
            assert client.request(method, path).status_code in {404, 405}
    assert seen == []


def test_request_keeps_auth_headers_and_only_identity_cookies():
    app, seen = gateway(lambda request: httpx.Response(204))
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/refresh",
            headers={
                "Authorization": "Bearer token",
                "Origin": ORIGIN,
                "Referer": f"{ORIGIN}/account",
                "User-Agent": "Browser/1.0",
                "Cookie": (
                    "refreshToken=abc; theme=dark; googleOAuth=sealed; loginDevice=dev; analytics=1"
                ),
                "X-User-Id": str(uuid4()),
                "X-Role": "ADMIN",
                "X-Forwarded-For": "10.0.0.1",
                "X-Forwarded-Proto": "https",
            },
        )
    sent = seen[0].headers
    assert sent["authorization"] == "Bearer token"
    assert sent["origin"] == ORIGIN and sent["referer"] == f"{ORIGIN}/account"
    assert sent["user-agent"] == "Browser/1.0"
    assert sent["cookie"] == "refreshToken=abc; googleOAuth=sealed; loginDevice=dev"
    assert sent["x-request-id"]
    for name in ("x-user-id", "x-role", "x-forwarded-for", "x-forwarded-proto"):
        assert name not in sent


def test_repeated_origin_headers_reach_identity_unchanged():
    # Identity refuses two Origin headers; collapsing them here would hide that.
    app, seen = gateway(lambda request: httpx.Response(204))
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/logout",
            headers=[("Origin", ORIGIN), ("Origin", "http://evil.example")],
        )
    assert seen[0].headers.get_list("origin") == [ORIGIN, "http://evil.example"]


def test_request_without_identity_cookies_sends_no_cookie_header():
    app, seen = gateway(lambda request: httpx.Response(204))
    with TestClient(app) as client:
        client.post("/api/v1/auth/logout", headers={"Cookie": "theme=dark"})
    assert "cookie" not in seen[0].headers


def test_one_users_session_cookie_is_never_replayed_for_another():
    # The gateway's shared upstream client must not remember Set-Cookie between requests.
    victim = "refreshToken=victim-session; HttpOnly; Path=/api/v1/auth; SameSite=Lax"

    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a"}, headers={"Set-Cookie": victim})
        return httpx.Response(401, json={"code": "AUTH_INVALID", "message": "no session"})

    app, seen = gateway(handler)
    with TestClient(app) as client:
        client.post("/api/v1/auth/login", json={}, headers={"Origin": ORIGIN})
        client.cookies.clear()  # a different browser from here on
        response = client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
        assert response.status_code == 401
        client.get("/api/v1/users/me")
    assert all("cookie" not in request.headers for request in seen[1:])
    for name in ("identity_client", "catalog_client", "inventory_client", "order_client"):
        assert not list(getattr(app.state, name).cookies.jar)


def test_json_body_is_forwarded_and_other_bodies_are_refused():
    app, seen = gateway(lambda request: httpx.Response(200, json={"accessToken": "t"}))
    with TestClient(app) as client:
        ok = client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
        refused = client.post(
            "/api/v1/auth/login", content=b"email=a", headers={"Content-Type": "text/plain"}
        )
    assert ok.status_code == 200
    assert seen[0].content == b'{"email":"a@b.co","password":"x"}'
    assert seen[0].headers["content-type"] == "application/json"
    assert refused.status_code == 400 and len(seen) == 1


def test_only_listed_query_parameters_are_forwarded():
    app, seen = gateway(
        lambda request: httpx.Response(
            302, headers={"Location": "https://accounts.google.com/o/oauth2/v2/auth?x=1"}
        )
    )
    with TestClient(app) as client:
        client.get(
            "/api/v1/auth/google/start?intent=link&display=redirect&next=http://evil.example",
            follow_redirects=False,
        )
        client.get(
            "/api/v1/auth/google/callback?code=c&state=s&scope=openid&authuser=0",
            follow_redirects=False,
        )
    assert dict(seen[0].url.params) == {"intent": "link", "display": "redirect"}
    assert dict(seen[1].url.params) == {"code": "c", "state": "s"}


def test_every_set_cookie_and_the_listed_headers_come_back():
    headers = [
        ("Set-Cookie", "refreshToken=new; Path=/api/v1/auth; HttpOnly; SameSite=lax"),
        ("Set-Cookie", "googleOAuth=; Max-Age=0; Path=/api/v1/auth/google"),
        ("Set-Cookie", "googleLinkTicket=; Max-Age=0; Path=/api/v1/auth/google"),
        ("Cache-Control", "no-store"),
        ("Referrer-Policy", "no-referrer"),
        ("Content-Security-Policy", "default-src 'none'; script-src 'sha256-abc'"),
        ("X-Content-Type-Options", "nosniff"),
        ("Server", "private-server"),
        ("X-Internal", "private"),
    ]
    app, _ = gateway(
        lambda request: httpx.Response(
            200, headers=[*headers, ("Content-Type", "text/html; charset=utf-8")], text="<p>ok</p>"
        )
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/google/callback?code=c&state=s")
    assert response.status_code == 200 and response.text == "<p>ok</p>"
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers.get_list("set-cookie") == [value for name, value in headers[:3]]
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "x-internal" not in response.headers
    assert response.headers.get("server") != "private-server"


def test_no_content_and_retry_after_pass_through():
    app, _ = gateway(lambda request: httpx.Response(204, headers={"Set-Cookie": "refreshToken="}))
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/logout")
    assert response.status_code == 204 and response.content == b""
    assert response.headers["set-cookie"] == "refreshToken="
    assert response.headers["cache-control"] == "no-store"

    limited = {"code": "RATE_LIMITED", "message": "Too many requests", "requestId": "theirs"}
    app, _ = gateway(
        lambda request: httpx.Response(429, headers={"Retry-After": "30"}, json=limited)
    )
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={})
    assert response.status_code == 429 and response.headers["retry-after"] == "30"
    body = response.json()
    assert body["code"] == "RATE_LIMITED" and body["requestId"] == response.headers["x-request-id"]


@pytest.mark.parametrize(
    ("path", "location", "allowed"),
    [
        ("/api/v1/auth/google/start", "https://accounts.google.com/o/oauth2/v2/auth?a=1", True),
        ("/api/v1/auth/google/callback", "/login?google=success", True),
        ("/api/v1/auth/google/start", "/login?google=error&code=X", True),
        ("/api/v1/auth/google/callback", "https://accounts.google.com/o/oauth2/v2/auth", False),
        ("/api/v1/auth/google/start", "https://accounts.google.com.evil.example/", False),
        ("/api/v1/auth/google/callback", "//evil.example/login", False),
        ("/api/v1/auth/google/callback", "/\\evil.example", False),
        ("/api/v1/auth/google/callback", "http://evil.example/login", False),
        ("/api/v1/auth/google/callback", "/login next", False),
        ("/api/v1/auth/google/callback", None, False),
    ],
)
def test_redirects_stay_on_site_except_start_to_google(path, location, allowed):
    headers = {"Location": location} if location is not None else {}
    app, _ = gateway(lambda request: httpx.Response(302, headers=headers))
    with TestClient(app) as client:
        response = client.get(path, follow_redirects=False)
    if allowed:
        assert response.status_code == 302 and response.headers["location"] == location
        assert response.content == b""
    else:
        assert response.status_code == 502
        assert response.json()["code"] == "UPSTREAM_INVALID_RESPONSE"
        assert "location" not in response.headers


def _connect_error(request):
    raise httpx.ConnectError("private detail", request=request)


@pytest.mark.parametrize(
    ("handler", "status", "code"),
    [
        (_connect_error, 503, "DEPENDENCY_UNAVAILABLE"),
        (lambda request: httpx.Response(500, text="private stack"), 502, None),
        (lambda request: httpx.Response(418, json={}), 502, None),
        (lambda request: httpx.Response(200, text="private text"), 502, None),
        (lambda request: httpx.Response(200, json=["not", "an", "object"]), 502, None),
        (lambda request: httpx.Response(401, json={"detail": "private"}), 502, None),
        # HTML is accepted only from the Google callback.
        (
            lambda request: httpx.Response(
                200, headers={"Content-Type": "text/html"}, text="<script>x</script>"
            ),
            502,
            None,
        ),
    ],
)
def test_bad_upstream_answers_are_sanitized(handler, status, code):
    app, _ = gateway(handler)
    with TestClient(app) as client:
        response = client.get("/api/v1/users/me")
    assert response.status_code == status
    assert response.json()["code"] == (code or "UPSTREAM_INVALID_RESPONSE")
    assert "private" not in response.text


def test_error_body_keeps_only_public_fields_and_gateway_request_id():
    body = {"code": "AUTH_INVALID", "message": "Invalid", "requestId": "x", "trace": "private"}
    app, seen = gateway(lambda request: httpx.Response(401, json=body))
    request_id = str(uuid4())
    with TestClient(app) as client:
        response = client.get("/api/v1/users/me", headers={"X-Request-Id": request_id})
    assert response.status_code == 401
    assert response.json() == {
        "code": "AUTH_INVALID",
        "message": "Invalid",
        "requestId": request_id,
    }
    assert seen[0].headers["x-request-id"] == request_id


def test_identity_url_must_be_a_plain_origin():
    with pytest.raises(ValueError):
        Settings(_env_file=None, identity_base_url="http://identity.test/api")
    assert str(Settings(_env_file=None).identity_base_url) == "http://127.0.0.1:3001/"


# --- against the real Identity app ---------------------------------------------------------

COOKIE_SECRET = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip("=")
GOOGLE = {
    "auth_trusted_origins": ORIGIN,
    "google_client_id": "client-id.apps.googleusercontent.com",
    "google_client_secret": SecretStr("client-secret-value"),
    "google_redirect_uri": f"{ORIGIN}/api/v1/auth/google/callback",
    "oauth_cookie_secret": SecretStr(COOKIE_SECRET),
}


def through_gateway(identity_settings, exercise):
    """Run Identity and the Gateway in one event loop, the Gateway calling Identity by ASGI."""
    identity = create_identity(identity_settings)
    app = create_app(Settings(_env_file=None), identity_transport=httpx.ASGITransport(identity))

    async def run():
        async with (
            identity.router.lifespan_context(identity),
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://localhost:3100"
            ) as client,
        ):
            return await exercise(client)

    return asyncio.run(run())


def test_google_start_through_gateway_redirects_with_its_cookie():
    settings = IdentitySettings(_env_file=None, jwt_private_key_pem=SecretStr(PEM), **GOOGLE)

    async def exercise(client):
        return await client.get("/api/v1/auth/google/start?display=redirect")

    response = through_gateway(settings, exercise)
    assert response.status_code == 302
    assert response.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    cookie = response.headers["set-cookie"]
    assert cookie.startswith("googleOAuth=") and "HttpOnly" in cookie
    assert "Path=/api/v1/auth/google" in cookie
    assert response.headers["cache-control"] == "no-store"


def test_origin_check_of_identity_still_applies_through_gateway():
    settings = IdentitySettings(_env_file=None, jwt_private_key_pem=SecretStr(PEM), **GOOGLE)

    async def exercise(client):
        evil = await client.post("/api/v1/auth/refresh", headers={"Origin": "http://evil.example"})
        twice = await client.post(
            "/api/v1/auth/refresh", headers=[("Origin", ORIGIN), ("Origin", ORIGIN)]
        )
        trusted = await client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
        return evil, twice, trusted

    evil, twice, trusted = through_gateway(settings, exercise)
    assert evil.status_code == 403 and evil.json()["code"] == "FORBIDDEN"
    assert twice.status_code == 403
    # Past the Origin check; this app has no database, so Identity answers 503.
    assert trusted.status_code == 503


@pytest.mark.integration
def test_register_login_refresh_logout_through_gateway(identity_database):  # noqa: F811
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    origin = {"Origin": ORIGIN}

    async def exercise(client):
        results = {}
        results["register"] = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "buyer@example.com",
                "fullName": "Người Mua",
                "password": PASSWORD,
                "acceptedPolicyVersion": "2026-12-16",
            },
        )
        results["login"] = await client.post(
            "/api/v1/auth/login", json={"email": "buyer@example.com", "password": PASSWORD}
        )
        token = results["login"].json()["accessToken"]
        results["me"] = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
        )
        first_cookie = client.cookies.get("refreshToken")
        results["refresh"] = await client.post("/api/v1/auth/refresh", headers=origin)
        results["rotated"] = client.cookies.get("refreshToken") != first_cookie
        results["logout"] = await client.post("/api/v1/auth/logout", headers=origin)
        results["after"] = await client.post("/api/v1/auth/refresh", headers=origin)
        return results

    results = through_gateway(settings, exercise)
    assert results["register"].status_code == 201
    login = results["login"]
    assert login.status_code == 200 and login.json()["user"]["email"] == "buyer@example.com"
    cookie = login.headers["set-cookie"]
    assert cookie.startswith("refreshToken=") and "HttpOnly" in cookie
    assert "Path=/api/v1/auth" in cookie and "samesite=lax" in cookie.lower()
    me = results["me"].json()
    assert (me["role"], me["status"]) == ("CUSTOMER", "ACTIVE")
    assert results["refresh"].status_code == 200 and results["rotated"]
    assert results["logout"].status_code == 204
    assert "Max-Age=0" in results["logout"].headers["set-cookie"]
    assert results["after"].status_code == 401


def test_forgot_password_202_reaches_the_browser_with_no_body():
    app, seen = gateway(lambda request: httpx.Response(202, headers={"cache-control": "no-store"}))
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/password/forgot", json={"email": "a@b.co", "locale": "en"}
        )
    assert response.status_code == 202 and response.content == b""
    assert response.headers["cache-control"] == "no-store"
    assert json.loads(seen[0].content) == {"email": "a@b.co", "locale": "en"}


def test_address_book_patch_body_is_forwarded_and_ids_must_be_uuids():
    app, seen = gateway(lambda request: httpx.Response(200, json={"id": "x"}))
    with TestClient(app) as client:
        path = "/api/v1/users/me/addresses/10000000-0000-4000-8000-000000000001"
        response = client.patch(path, json={"isDefault": True})
        assert response.status_code == 200
        assert json.loads(seen[0].content) == {"isDefault": True}
        assert seen[0].headers["content-type"] == "application/json"
        assert (
            client.patch(path, content=b"x", headers={"Content-Type": "text/plain"}).status_code
            == 400
        )
        assert client.delete("/api/v1/users/me/addresses/not-a-uuid").status_code in {400, 404, 422}
    assert len(seen) == 1
