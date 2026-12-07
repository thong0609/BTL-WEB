"""Payment HTTP authentication: Identity for users, bearer credential for Order."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from commerce_payment.db import session_dependency
from commerce_payment.main import create_app
from commerce_payment.models import PaymentAttempt
from commerce_payment.settings import Settings

CUSTOMER = UUID("6c0c7b0e-2f7e-4c3b-9b0a-6a1d2e3f4a5b")
OTHER_CUSTOMER = UUID("0e9d8c7b-6a5f-4e3d-8c2b-1a0f9e8d7c6b")
BEARER = {"Authorization": "Bearer user-token"}
SERVICE_TOKEN = "order-service-credential"


class IdentityMock:
    def __init__(self, *, role: str = "CUSTOMER", status: str = "ACTIVE") -> None:
        self.user_id = CUSTOMER
        self.role = role
        self.status = status
        self.failure: int | str | None = None
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path != "/api/v1/users/me":
            return httpx.Response(404)
        if self.failure == "timeout":
            raise httpx.ReadTimeout("identity down", request=request)
        if self.failure == "invalid-json":
            return httpx.Response(200, text="not-json")
        if isinstance(self.failure, int):
            return httpx.Response(self.failure)
        return httpx.Response(
            200, json={"id": str(self.user_id), "role": self.role, "status": self.status}
        )


class FakeSession:
    """Answers session.scalar() calls in order; enough for the read-only routes."""

    def __init__(self, *results: Any) -> None:
        self.results = list(results)

    async def scalar(self, _statement: Any) -> Any:
        return self.results.pop(0) if self.results else None


def make_app(identity: IdentityMock, *, session: FakeSession | None = None, **settings: Any) -> Any:
    app = create_app(
        Settings(_env_file=None, **settings),  # type: ignore[call-arg]
        transport=httpx.MockTransport(identity),
    )
    if session is not None:

        async def fake_session() -> AsyncIterator[FakeSession]:
            yield session

        app.dependency_overrides[session_dependency] = fake_session
    return app


def payment(owner: UUID) -> PaymentAttempt:
    now = datetime.now(UTC)
    return PaymentAttempt(
        id=uuid4(),
        order_id=uuid4(),
        customer_id=owner,
        operation_id=uuid4(),
        request_hash="0" * 64,
        method="SIMULATED",
        amount=150000,
        currency="VND",
        status="SUCCEEDED",
        simulation_scenario="SUCCESS",
        version=1,
        created_at=now,
        updated_at=now,
        succeeded_at=now,
    )


# Customer route ---------------------------------------------------------------


def test_forged_identity_headers_without_a_token_are_rejected() -> None:
    identity = IdentityMock()
    with TestClient(make_app(identity)) as client:
        response = client.get(
            f"/api/v1/payments/{uuid4()}",
            headers={"X-Customer-Id": str(CUSTOMER), "X-User-Role": "ADMIN"},
        )
    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert not identity.requests


def test_owner_reads_own_payment_and_token_is_forwarded_to_identity() -> None:
    identity = IdentityMock()
    own = payment(CUSTOMER)
    with TestClient(make_app(identity, session=FakeSession(own, None))) as client:
        response = client.get(f"/api/v1/payments/{own.id}", headers=BEARER)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(own.id)
    assert body["amount"] == "150000"  # money is a decimal string in the contract
    assert identity.requests[0].headers["Authorization"] == "Bearer user-token"


def test_payment_of_another_customer_is_reported_as_missing() -> None:
    identity = IdentityMock()
    foreign = payment(OTHER_CUSTOMER)
    with TestClient(make_app(identity, session=FakeSession(foreign))) as client:
        response = client.get(
            f"/api/v1/payments/{foreign.id}",
            headers={**BEARER, "X-Customer-Id": str(OTHER_CUSTOMER)},
        )
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (401, 401, "AUTH_INVALID"),
        (403, 403, "FORBIDDEN"),
        (500, 503, "DEPENDENCY_UNAVAILABLE"),
        ("timeout", 503, "DEPENDENCY_UNAVAILABLE"),
        ("invalid-json", 503, "DEPENDENCY_UNAVAILABLE"),
    ],
)
def test_identity_outcomes_map_to_the_error_contract(
    failure: int | str, status: int, code: str
) -> None:
    identity = IdentityMock()
    identity.failure = failure
    with TestClient(make_app(identity, session=FakeSession())) as client:
        response = client.get(f"/api/v1/payments/{uuid4()}", headers=BEARER)
    assert response.status_code == status
    assert response.json()["code"] == code


def test_disabled_account_is_forbidden() -> None:
    identity = IdentityMock(status="DISABLED")
    with TestClient(make_app(identity, session=FakeSession())) as client:
        response = client.get(f"/api/v1/payments/{uuid4()}", headers=BEARER)
    assert response.status_code == 403


def test_authentication_runs_before_the_database_is_touched() -> None:
    # No session override and DATABASE_ENABLED is false: an anonymous call must still
    # get 401, not a database error.
    identity = IdentityMock()
    with TestClient(make_app(identity)) as client:
        assert client.get(f"/api/v1/payments/{uuid4()}").status_code == 401
        authorized = client.get(f"/api/v1/payments/{uuid4()}", headers=BEARER)
    assert authorized.status_code == 503
    assert authorized.json()["code"] == "DATABASE_UNAVAILABLE"


def test_routes_live_under_api_v1_only() -> None:
    identity = IdentityMock()
    with TestClient(make_app(identity)) as client:
        assert client.get(f"/payments/{uuid4()}", headers=BEARER).status_code == 404
        assert client.get("/admin/demo/payment-scenario", headers=BEARER).status_code == 404
    assert not identity.requests


# Demo ADMIN route -------------------------------------------------------------


def test_demo_scenario_requires_an_admin_verified_by_identity() -> None:
    identity = IdentityMock(role="CUSTOMER")
    with TestClient(make_app(identity, app_env="dev")) as client:
        forged = client.get("/api/v1/admin/demo/payment-scenario", headers={"X-User-Role": "ADMIN"})
        customer = client.get("/api/v1/admin/demo/payment-scenario", headers=BEARER)
    assert forged.status_code == 401
    assert customer.status_code == 403
    assert customer.json()["code"] == "FORBIDDEN"


def test_demo_scenario_admin_passes_authentication() -> None:
    identity = IdentityMock(role="ADMIN")
    with TestClient(make_app(identity, app_env="dev")) as client:
        response = client.get("/api/v1/admin/demo/payment-scenario", headers=BEARER)
    # Authorized; the disabled database is what stops the request here.
    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"


def test_demo_scenario_does_not_exist_outside_demo_environments() -> None:
    identity = IdentityMock(role="ADMIN")
    with TestClient(make_app(identity, app_env="production")) as client:
        response = client.put(
            "/api/v1/admin/demo/payment-scenario",
            headers=BEARER,
            json={"paymentScenario": "FAILURE", "refundScenario": "SUCCESS", "delaySeconds": 0},
        )
    assert response.status_code == 404
    assert not identity.requests


# Internal route ---------------------------------------------------------------


@pytest.mark.parametrize("token", [None, "", "   "])
def test_internal_route_is_closed_when_no_credential_is_configured(token: str | None) -> None:
    configured = None if token is None else SecretStr(token)
    identity = IdentityMock()
    with TestClient(make_app(identity, internal_service_token=configured)) as client:
        for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": f"Bearer {token}"}):
            response = client.get(f"/internal/payments/by-order/{uuid4()}", headers=headers)
            assert response.status_code == 503
            assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 401),
        ({"X-Internal-Token": SERVICE_TOKEN}, 401),
        ({"Authorization": "Bearer wrong-credential"}, 403),
        # Non-ASCII bytes must be a clean 403, not a TypeError from compare_digest.
        ({"Authorization": "Bearer café".encode("latin-1")}, 403),
    ],
)
def test_internal_route_rejects_missing_or_wrong_credentials(
    headers: dict[str, str | bytes], status: int
) -> None:
    identity = IdentityMock()
    app = make_app(identity, internal_service_token=SecretStr(SERVICE_TOKEN))
    with TestClient(app) as client:
        response = client.get(f"/internal/payments/by-order/{uuid4()}", headers=headers)
    assert response.status_code == status


def test_internal_route_accepts_the_order_bearer_credential() -> None:
    identity = IdentityMock()
    record = payment(CUSTOMER)
    app = make_app(
        identity,
        session=FakeSession(record, None),
        internal_service_token=SecretStr(SERVICE_TOKEN),
    )
    with TestClient(app) as client:
        response = client.get(
            f"/internal/payments/by-order/{record.order_id}",
            headers={"Authorization": f"Bearer {SERVICE_TOKEN}"},
        )
    assert response.status_code == 200
    assert response.json()["orderId"] == str(record.order_id)
    assert not identity.requests


def test_identity_url_must_be_a_plain_origin() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, identity_base_url="http://example.com:3001")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        Settings(_env_file=None, identity_base_url="https://idp.example/api")  # type: ignore[call-arg]
