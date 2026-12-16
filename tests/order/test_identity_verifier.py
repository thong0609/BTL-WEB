"""Order trusts only what Identity GET /api/v1/users/me says about a Bearer token."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from commerce_backend_common.errors import ServiceError
from commerce_order.clients.identity import IdentityTokenVerifier
from commerce_order.domain.enums import ActorRole
from commerce_order.main import create_app
from commerce_order.settings import Settings

USER_ID = uuid4()


def principal(**overrides):
    body = {
        "id": str(USER_ID),
        "email": "khach@example.com",
        "fullName": "Khách Hàng",
        "role": "CUSTOMER",
        "status": "ACTIVE",
        "emailVerified": True,
    }
    return {**body, **overrides}


def verify(handler, token="good-token"):
    async def exercise():
        async with httpx.AsyncClient(
            base_url="http://identity.test", transport=httpx.MockTransport(handler)
        ) as client:
            return await IdentityTokenVerifier(client)(token)

    return asyncio.run(exercise())


@pytest.mark.parametrize("role", ["CUSTOMER", "ADMIN"])
def test_active_user_becomes_the_actor(role):
    seen = []

    def identity(request):
        seen.append(request)
        return httpx.Response(200, json=principal(role=role))

    actor = verify(identity)

    assert actor.user_id == USER_ID and actor.role == ActorRole(role)
    assert seen[0].method == "GET" and seen[0].url.path == "/api/v1/users/me"
    assert seen[0].headers["authorization"] == "Bearer good-token"


@pytest.mark.parametrize("verified", [True, False])
def test_the_email_state_comes_from_identity(verified):
    actor = verify(lambda request: httpx.Response(200, json=principal(emailVerified=verified)))
    assert actor.email_verified is verified


@pytest.mark.parametrize("value", ["missing", "true", 1, None])
def test_identity_that_does_not_say_whether_the_email_is_verified_is_not_trusted(value):
    body = principal()
    if value == "missing":
        del body["emailVerified"]
    else:
        body["emailVerified"] = value
    with pytest.raises(ServiceError) as caught:
        verify(lambda request: httpx.Response(200, json=body))
    assert caught.value.status == 503


def test_rejected_token_is_auth_invalid():
    with pytest.raises(ServiceError) as caught:
        verify(lambda request: httpx.Response(401, json={"code": "AUTH_INVALID"}))
    assert (caught.value.status, caught.value.code) == (401, "AUTH_INVALID")


def test_disabled_user_is_forbidden():
    # Identity answers 200 for a DISABLED user and leaves the decision to the caller.
    with pytest.raises(ServiceError) as caught:
        verify(lambda request: httpx.Response(200, json=principal(status="DISABLED")))
    assert (caught.value.status, caught.value.code) == (403, "FORBIDDEN")


def test_blank_token_never_reaches_identity():
    seen = []
    with pytest.raises(ServiceError) as caught:
        verify(lambda request: seen.append(request) or httpx.Response(200), token="  ")
    assert caught.value.status == 401 and seen == []


def _raise_connect(request):
    raise httpx.ConnectError("private detail", request=request)


def _raise_timeout(request):
    raise httpx.ReadTimeout("private detail", request=request)


@pytest.mark.parametrize(
    "handler",
    [
        _raise_connect,
        _raise_timeout,
        lambda request: httpx.Response(500, text="private detail"),
        lambda request: httpx.Response(403),
        lambda request: httpx.Response(302, headers={"Location": "http://evil.example"}),
        lambda request: httpx.Response(200, text="not json"),
        lambda request: httpx.Response(200, json=principal(role="SUPERUSER")),
        lambda request: httpx.Response(200, json=principal(id="not-a-uuid")),
        lambda request: httpx.Response(200, json={"id": str(USER_ID)}),
    ],
    ids=[
        "connect",
        "timeout",
        "5xx",
        "403",
        "redirect",
        "not-json",
        "unknown-role",
        "bad-id",
        "missing-fields",
    ],
)
def test_identity_trouble_fails_closed_as_auth_unavailable(handler):
    with pytest.raises(ServiceError) as caught:
        verify(handler)
    assert (caught.value.status, caught.value.code) == (503, "AUTH_UNAVAILABLE")
    assert "private" not in caught.value.public_message


def test_app_uses_identity_by_default_and_closes_the_client(create_payload):
    calls = []

    def identity(request):
        calls.append(request)
        role = "ADMIN" if request.headers["authorization"] == "Bearer admin" else "CUSTOMER"
        return httpx.Response(200, json=principal(role=role))

    app = create_app(Settings(app_env="test"), identity_transport=httpx.MockTransport(identity))
    with TestClient(app) as client:
        # An ADMIN vouched for by Identity is still not allowed to buy.
        admin = client.post(
            "/api/v1/orders", json=create_payload, headers={"Authorization": "Bearer admin"}
        )
        assert admin.status_code == 403 and admin.json()["code"] == "FORBIDDEN"
        # A CUSTOMER passes authentication and reaches the order logic (no database here).
        customer = client.post(
            "/api/v1/orders/quote",
            json={"items": [{"productId": str(uuid4()), "quantity": 1}]},
            headers={"Authorization": "Bearer customer"},
        )
        assert customer.status_code == 503
        assert customer.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert len(calls) == 2
    assert {str(request.url).split("/api")[0] for request in calls} == {"http://127.0.0.1:3001"}
    assert app.state.identity_client.is_closed
    assert app.state.token_verifier is None


def test_injected_verifier_takes_precedence():
    async def fixed(token):
        raise ServiceError(401, "AUTH_INVALID", "Authentication required")

    def identity(request):
        raise AssertionError("Identity must not be called when a verifier is injected")

    app = create_app(
        Settings(app_env="test"),
        token_verifier=fixed,
        identity_transport=httpx.MockTransport(identity),
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/orders", headers={"Authorization": "Bearer x"})
    assert response.status_code == 401


def test_identity_url_must_be_a_plain_origin():
    with pytest.raises(ValueError):
        Settings(app_env="test", identity_base_url="http://user:pw@identity.test/")
    with pytest.raises(ValueError):
        Settings(app_env="test", identity_base_url="http://identity.test/api")
    assert str(Settings(app_env="test").identity_base_url) == "http://127.0.0.1:3001/"
