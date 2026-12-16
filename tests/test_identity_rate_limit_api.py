"""Rate limiting on login, register and link/begin through the real ``create_app`` (BE-4).

The database layer is replaced by small fakes (no Postgres, no Argon2), so every test is
deterministic and uses a fake clock for the limiter. The fakes raise exactly the
``ServiceError`` values the real services raise; the real services are covered elsewhere.
"""

import asyncio
import base64
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import SecretStr

from commerce_backend_common.application import build_app
from commerce_backend_common.errors import ServiceError
from commerce_identity import api, google_api
from commerce_identity.access_tokens import (
    AccessTokenService,
    IssuedAccessToken,
    load_private_key,
)
from commerce_identity.auth_service import LoginResult, UserView
from commerce_identity.db import session_dependency
from commerce_identity.email_verification import IssuedVerification
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

ORIGIN = "http://localhost:3100"
ISSUER = "commerce-identity-service"
LOGIN = "/api/v1/auth/login"
REGISTER = "/api/v1/auth/register"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
LINK_BEGIN = "/api/v1/auth/google/link/begin"
ME = "/api/v1/users/me"
IDENTITIES = "/api/v1/users/me/identities"
PASSWORD = "correct horse battery"
START = datetime(2026, 12, 11, 9, 0, 0, tzinfo=UTC)
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = PRIVATE_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
COOKIE_SECRET = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip("=")
USER_ID = UUID("00000000-0000-4000-8000-000000000001")
OTHER_ID = UUID("00000000-0000-4000-8000-000000000002")
# PyJWT checks expiry against the real clock, so test tokens come from a real-time issuer.
REAL_TOKENS = AccessTokenService(
    private_key=load_private_key(PEM), issuer=ISSUER, clock=lambda: datetime.now(UTC)
)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


class FakeIdentity:
    """Stands in for register_user, login_user and begin_google_link."""

    def __init__(self) -> None:
        # email -> (password, status)
        self.users: dict[str, tuple[str, str]] = {}
        self.accounts: dict[UUID, tuple[str, str]] = {}  # id -> (password, status)
        self.login_calls = 0
        self.register_calls = 0
        self.link_calls = 0

    def view(self, email: str, status: str = "ACTIVE") -> UserView:
        return UserView(id=USER_ID, email=email, full_name="Test", role="CUSTOMER", status=status)

    async def login_user(self, session: Any, *, email: str, password: str, **_: Any) -> LoginResult:
        self.login_calls += 1
        known = self.users.get(email)
        if known is None or known[0] != password:
            raise ServiceError(401, "AUTH_INVALID", "Invalid email or password")
        if known[1] != "ACTIVE":
            raise ServiceError(403, "FORBIDDEN", "This account cannot sign in")
        return LoginResult(
            user=self.view(email),
            access_token=IssuedAccessToken(token="t", expires_in=900, expires_at=START),
            refresh_token="r" * 43,
            refresh_expires_at=START + timedelta(days=7),
        )

    async def register_user(self, session: Any, *, email: str, password: str, **_: Any) -> UserView:
        self.register_calls += 1
        if email in self.users:
            raise ServiceError(409, "CONFLICT", "Request conflicts with current state")
        self.users[email] = (password, "ACTIVE")
        return self.view(email)

    async def begin_google_link(
        self,
        session: Any,
        *,
        authorization: str | None,
        password: str,
        access_tokens: AccessTokenService,
    ) -> UserView:
        self.link_calls += 1
        _, _, token = (authorization or "").partition(" ")
        try:
            user_id = access_tokens.verify(token).user_id
        except Exception:
            raise ServiceError(401, "AUTH_INVALID", "Invalid access token") from None
        account = self.accounts.get(user_id)
        if account is None:
            raise ServiceError(401, "AUTH_INVALID", "Invalid access token")
        if account[1] != "ACTIVE":
            raise ServiceError(403, "FORBIDDEN", "This account cannot sign in")
        if account[0] != password:
            raise ServiceError(403, "REAUTH_FAILED", "Re-authentication failed")
        return self.view("user@example.com")


class Harness:
    def __init__(self, client: TestClient, fake: FakeIdentity, clock: Clock) -> None:
        self.client = client
        self.fake = fake
        self.clock = clock

    def login(self, email: str = "user@example.com", password: str = "wrong-password"):
        return self.client.post(LOGIN, json={"email": email, "password": password})

    def register(self, email: str = "new@example.com"):
        body = {
            "email": email,
            "fullName": "Nguyễn An",
            "password": PASSWORD,
            "acceptedPolicyVersion": "2026-12-16",
        }
        return self.client.post(REGISTER, json=body)

    def link(self, *, user_id: UUID = USER_ID, password: str = "wrong-password", token=None):
        token = token if token is not None else REAL_TOKENS.issue(user_id).token
        return self.client.post(
            LINK_BEGIN,
            json={"password": password},
            headers={"Authorization": f"Bearer {token}", "Origin": ORIGIN},
        )


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "jwt_private_key_pem": SecretStr(PEM),
        "oauth_cookie_secret": SecretStr(COOKIE_SECRET),
        "auth_trusted_origins": (ORIGIN,),
    }
    values.update(overrides)
    return Settings(**values)


def install_fakes(monkeypatch: pytest.MonkeyPatch, app: Any) -> FakeIdentity:
    fake = FakeIdentity()
    fake.users["user@example.com"] = (PASSWORD, "ACTIVE")
    fake.users["disabled@example.com"] = (PASSWORD, "DISABLED")
    fake.accounts[USER_ID] = (PASSWORD, "ACTIVE")
    fake.accounts[OTHER_ID] = (PASSWORD, "DISABLED")
    monkeypatch.setattr(api, "login_user", fake.login_user)
    monkeypatch.setattr(api, "register_user", fake.register_user)

    async def issue_verification(_session, *, user_id, ttl, clock):
        return IssuedVerification(email="new@example.com", full_name="Nguyễn An", token="t" * 43)

    monkeypatch.setattr(api, "issue_verification", issue_verification)
    monkeypatch.setattr(google_api, "begin_google_link", fake.begin_google_link)

    async def no_session():
        yield object()

    app.dependency_overrides[session_dependency] = no_session
    return fake


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch):
    """The real default thresholds: login 10/900 s, register 5/3600 s, link 5/900 s."""
    clock = Clock()
    app = create_app(make_settings(), clock=clock)
    fake = install_fakes(monkeypatch, app)
    with TestClient(app) as client:
        yield Harness(client, fake, clock)


def assert_rate_limited(response, retry_after: int) -> None:
    assert response.status_code == 429
    body = response.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["message"] == "Too many requests"
    assert isinstance(body["requestId"], str)
    assert body["requestId"]
    seconds = body["details"]["retryAfterSeconds"]
    assert type(seconds) is int
    assert seconds >= 1
    assert seconds == retry_after
    assert set(body) == {"code", "message", "requestId", "details"}
    assert body["details"] == {"retryAfterSeconds": retry_after}
    assert response.headers["Retry-After"] == str(retry_after)
    assert response.headers["Cache-Control"] == "no-store"


# --- thresholds -------------------------------------------------------------------------


def test_login_refuses_the_eleventh_wrong_password_and_recovers_after_the_window(harness) -> None:
    for _ in range(10):
        assert harness.login().status_code == 401
    calls = harness.fake.login_calls
    assert_rate_limited(harness.login(), 900)
    assert harness.fake.login_calls == calls  # refused before the login service ran
    harness.clock.advance(seconds=899)
    assert_rate_limited(harness.login(), 1)
    harness.clock.advance(seconds=1)
    assert harness.login().status_code == 401


def test_register_refuses_the_sixth_request_and_recovers_after_the_window(harness) -> None:
    for _ in range(5):
        assert harness.register().status_code in (201, 409)
    calls = harness.fake.register_calls
    assert_rate_limited(harness.register(), 3600)
    assert harness.fake.register_calls == calls
    harness.clock.advance(seconds=3600)
    assert harness.register(email="another@example.com").status_code == 201


def test_link_begin_refuses_the_sixth_wrong_password_and_recovers_after_the_window(
    harness,
) -> None:
    for _ in range(5):
        assert harness.link().status_code == 403
    calls = harness.fake.link_calls
    assert_rate_limited(harness.link(), 900)
    assert harness.fake.link_calls == calls
    harness.clock.advance(seconds=900)
    assert harness.link().status_code == 403


def test_retry_after_is_rounded_up_to_a_whole_second(harness) -> None:
    for _ in range(10):
        harness.login()
    harness.clock.advance(seconds=10, milliseconds=500)
    assert_rate_limited(harness.login(), 890)  # 889.5 s left


def test_custom_thresholds_come_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    settings = make_settings(rate_limit_login_attempts=2, rate_limit_login_window_seconds=7)
    app = create_app(settings, clock=clock)
    install_fakes(monkeypatch, app)
    with TestClient(app) as client:
        harness = Harness(client, FakeIdentity(), clock)
        assert harness.login().status_code == 401
        assert harness.login().status_code == 401
        assert_rate_limited(harness.login(), 7)


# --- what is counted ----------------------------------------------------------------------


def test_429_is_identical_for_registered_and_unregistered_emails(harness) -> None:
    for _ in range(10):
        harness.login("user@example.com")
        harness.login("nobody@example.com")
    known = harness.login("user@example.com")
    unknown = harness.login("nobody@example.com")
    assert known.status_code == unknown.status_code == 429
    assert {k: v for k, v in known.json().items() if k != "requestId"} == {
        k: v for k, v in unknown.json().items() if k != "requestId"
    }
    for name in ("Retry-After", "Cache-Control", "Content-Type"):
        assert known.headers[name] == unknown.headers[name]


def test_register_429_is_identical_for_taken_and_free_emails(harness) -> None:
    for _ in range(5):
        harness.register("user@example.com")  # 409 each time
        harness.register("free@example.com")  # first one 201, then 409
    taken = harness.register("user@example.com")
    free = harness.register("free@example.com")
    assert taken.status_code == free.status_code == 429
    assert taken.json()["details"] == free.json()["details"]
    assert taken.headers["Retry-After"] == free.headers["Retry-After"]


def test_every_spelling_of_an_email_shares_one_counter(harness) -> None:
    spellings = ["user@example.com", "USER@EXAMPLE.COM", " User@Example.Com ", "uSeR@example.com"]
    for index in range(10):
        assert harness.login(spellings[index % len(spellings)]).status_code == 401
    for spelling in spellings:
        assert harness.login(spelling).status_code == 429


def test_different_emails_have_separate_counters(harness) -> None:
    for _ in range(10):
        harness.login("user@example.com")
    assert harness.login("user@example.com").status_code == 429
    assert harness.login("someone-else@example.com").status_code == 401


def test_login_403_for_a_disabled_account_is_not_counted(harness) -> None:
    for _ in range(50):
        assert harness.login("disabled@example.com", PASSWORD).status_code == 403
    assert harness.login("disabled@example.com", "wrong-password").status_code == 401


def test_a_successful_login_clears_the_counter(harness) -> None:
    for _ in range(9):
        assert harness.login().status_code == 401
    assert harness.login(password=PASSWORD).status_code == 200
    for _ in range(10):
        assert harness.login().status_code == 401
    assert harness.login().status_code == 429


def test_request_that_fails_validation_is_not_counted(harness) -> None:
    for _ in range(30):
        response = harness.client.post(LOGIN, json={"email": "not-an-email", "password": "x"})
        assert response.status_code == 400
    for _ in range(30):
        response = harness.client.post(REGISTER, json={"email": "a@example.com"})
        assert response.status_code == 400
    assert harness.login().status_code == 401
    assert harness.register().status_code == 201


def test_login_and_register_counters_are_independent(harness) -> None:
    for _ in range(10):
        harness.login("new@example.com")
    assert harness.login("new@example.com").status_code == 429
    assert harness.register("new@example.com").status_code == 201


def test_link_begin_counts_by_user_not_by_email_or_ip(harness) -> None:
    for _ in range(5):
        assert harness.link().status_code == 403
    assert harness.link().status_code == 429
    # Another user with the same client address is unaffected; a DISABLED one never counts.
    harness.fake.accounts[OTHER_ID] = (PASSWORD, "ACTIVE")
    assert harness.link(user_id=OTHER_ID).status_code == 403


def test_link_begin_disabled_account_and_bad_tokens_are_not_counted(harness) -> None:
    for _ in range(20):
        assert harness.link(user_id=OTHER_ID).status_code == 403  # DISABLED, FORBIDDEN
        assert harness.link(token="not-a-token").status_code == 401
    unknown = UUID("00000000-0000-4000-8000-000000000009")
    for _ in range(20):
        assert harness.link(user_id=unknown).status_code == 401  # valid token, no such user
    assert harness.link().status_code == 403  # the real user still has all five attempts
    for _ in range(4):
        assert harness.link().status_code == 403
    assert harness.link().status_code == 429


def test_link_begin_with_the_right_password_clears_the_counter(harness) -> None:
    for _ in range(4):
        assert harness.link().status_code == 403
    assert harness.link(password=PASSWORD).status_code == 204
    for _ in range(5):
        assert harness.link().status_code == 403
    assert harness.link().status_code == 429


def test_the_real_limiter_state_is_not_keyed_by_the_client_address(harness) -> None:
    # TestClient always connects from the same address; two accounts must still be independent.
    for _ in range(10):
        harness.login("user@example.com")
    assert harness.login("user@example.com").status_code == 429
    assert harness.login("fresh@example.com").status_code == 401


# --- endpoints that must never be limited ------------------------------------------------


def test_users_me_is_never_rate_limited(harness, monkeypatch: pytest.MonkeyPatch) -> None:
    async def current_user(session, *, authorization, access_tokens):
        return harness.fake.view("user@example.com")

    monkeypatch.setattr(api, "get_current_user", current_user)
    headers = {"Authorization": f"Bearer {REAL_TOKENS.issue(USER_ID).token}"}
    for _ in range(1000):
        assert harness.client.get(ME, headers=headers).status_code == 200


def test_identities_refresh_and_logout_are_not_counted(
    harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def identities(session, *, authorization, access_tokens):
        from commerce_identity.google_service import IdentitiesView

        return IdentitiesView(has_password=True, identities=[])

    async def refresh(session, **_):
        raise ServiceError(401, "AUTH_INVALID", "Invalid session")

    async def logout(session, **_):
        return None

    monkeypatch.setattr(api, "list_identities", identities)
    monkeypatch.setattr(api, "refresh_session", refresh)
    monkeypatch.setattr(api, "logout_session", logout)
    headers = {"Authorization": f"Bearer {REAL_TOKENS.issue(USER_ID).token}"}
    cookie = {"Origin": ORIGIN}
    for _ in range(60):
        assert harness.client.get(IDENTITIES, headers=headers).status_code == 200
        assert harness.client.post(REFRESH, headers=cookie).status_code == 401
        assert harness.client.post(LOGOUT, headers=cookie).status_code == 204
    # None of that used up a login or link attempt.
    for _ in range(10):
        assert harness.login().status_code == 401
    assert harness.login().status_code == 429


# --- concurrency -------------------------------------------------------------------------


def run_concurrent(
    monkeypatch: pytest.MonkeyPatch,
    *,
    allowed: int,
    extra: int,
    settings: Settings,
    send: Callable[[httpx.AsyncClient, int], Any],
    fake_target: str,
) -> list[httpx.Response]:
    """Send allowed+extra requests at once; the guarded body waits on an asyncio.Barrier."""
    clock = Clock()
    app = create_app(settings, clock=clock)
    fake = install_fakes(monkeypatch, app)
    barrier = asyncio.Barrier(allowed)
    entered: list[int] = []

    async def guarded(*args: Any, **kwargs: Any):
        entered.append(1)
        # Exactly `allowed` requests must be inside at the same time; one more would hang here.
        await asyncio.wait_for(barrier.wait(), timeout=5)
        raise ServiceError(401, "AUTH_INVALID", "Invalid email or password")

    async def guarded_link(*args: Any, **kwargs: Any):
        entered.append(1)
        await asyncio.wait_for(barrier.wait(), timeout=5)
        raise ServiceError(403, "REAUTH_FAILED", "Re-authentication failed")

    async def guarded_register(*args: Any, **kwargs: Any):
        entered.append(1)
        await asyncio.wait_for(barrier.wait(), timeout=5)
        raise ServiceError(409, "CONFLICT", "Request conflicts with current state")

    replacement = {
        "login": (api, "login_user", guarded),
        "register": (api, "register_user", guarded_register),
        "link": (google_api, "begin_google_link", guarded_link),
    }[fake_target]
    monkeypatch.setattr(replacement[0], replacement[1], replacement[2])
    assert fake is not None

    async def main() -> list[httpx.Response]:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return list(
                    await asyncio.gather(*(send(client, index) for index in range(allowed + extra)))
                )

    responses = asyncio.run(main())
    assert len(entered) == allowed
    return responses


def test_race_login_exactly_n_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    n, k = 4, 6
    settings = make_settings(rate_limit_login_attempts=n)

    def send(client, _index):
        return client.post(LOGIN, json={"email": "user@example.com", "password": "bad"})

    responses = run_concurrent(
        monkeypatch, allowed=n, extra=k, settings=settings, send=send, fake_target="login"
    )
    statuses = sorted(response.status_code for response in responses)
    assert statuses == [401] * n + [429] * k


def test_race_register_exactly_n_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    n, k = 3, 5
    settings = make_settings(rate_limit_register_attempts=n)

    def send(client, _index):
        body = {
            "email": "x@example.com",
            "fullName": "A",
            "password": PASSWORD,
            "acceptedPolicyVersion": "2026-12-16",
        }
        return client.post(REGISTER, json=body)

    responses = run_concurrent(
        monkeypatch, allowed=n, extra=k, settings=settings, send=send, fake_target="register"
    )
    assert sorted(r.status_code for r in responses) == [409] * n + [429] * k


def test_race_link_begin_exactly_n_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    n, k = 3, 4
    settings = make_settings(rate_limit_link_begin_attempts=n)
    token = REAL_TOKENS.issue(USER_ID).token

    def send(client, _index):
        return client.post(
            LINK_BEGIN,
            json={"password": "bad"},
            headers={"Authorization": f"Bearer {token}", "Origin": ORIGIN},
        )

    responses = run_concurrent(
        monkeypatch, allowed=n, extra=k, settings=settings, send=send, fake_target="link"
    )
    assert sorted(r.status_code for r in responses) == [403] * n + [429] * k


# --- memory bound through the app --------------------------------------------------------


def test_the_app_keeps_at_most_max_keys_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    app = create_app(make_settings(rate_limit_max_keys=25), clock=clock)
    install_fakes(monkeypatch, app)
    with TestClient(app) as client:
        harness = Harness(client, FakeIdentity(), clock)
        for index in range(200):
            assert harness.login(f"user{index}@example.com").status_code == 401
            assert len(app.state.rate_limits.store) <= 25
        assert len(app.state.rate_limits.store) == 25


# --- the 429 handler touches nothing else ------------------------------------------------

PROBE_ERRORS = [
    (400, "VALIDATION_ERROR", "Invalid request data", {"fields": []}),
    (401, "AUTH_INVALID", "Invalid email or password", None),
    (403, "FORBIDDEN", "This account cannot sign in", None),
    (404, "NOT_FOUND", "Resource not found", None),
    (409, "CONFLICT", "Request conflicts with current state", None),
    (422, "UNPROCESSABLE", "Cannot process", {"a": 1}),
    (500, "INTERNAL", "Server error", None),
    (503, "DEPENDENCY_UNAVAILABLE", "Authentication is not available", None),
    # A plain ServiceError that merely uses status 429 is NOT given the new headers.
    (429, "RATE_LIMITED", "Too many requests", {"retryAfterSeconds": 3}),
]


def probe_router() -> APIRouter:
    probe = APIRouter()

    @probe.get("/probe/{index}")
    async def raise_error(index: int) -> None:
        status, code, message, details = PROBE_ERRORS[index]
        raise ServiceError(status, code, message, details=details)

    return probe


@pytest.mark.parametrize("index", range(len(PROBE_ERRORS)))
def test_other_service_errors_are_answered_exactly_as_before(index: int) -> None:
    settings = make_settings()
    current = create_app(settings)
    current.include_router(probe_router())
    # The reference app is built without any rate-limit code: only backend-common.
    reference = build_app(settings)
    reference.include_router(probe_router())
    with TestClient(current) as new_client, TestClient(reference) as old_client:
        new = new_client.get(f"/probe/{index}")
        old = old_client.get(f"/probe/{index}")
    new_body = {k: v for k, v in new.json().items() if k != "requestId"}
    old_body = {k: v for k, v in old.json().items() if k != "requestId"}
    assert new.status_code == old.status_code == PROBE_ERRORS[index][0]
    assert new_body == old_body
    assert "Retry-After" not in new.headers
    assert "Retry-After" not in old.headers

    def comparable(response: httpx.Response) -> dict[str, str]:
        return {k: v for k, v in response.headers.items() if k not in {"x-request-id", "date"}}

    assert comparable(new) == comparable(old)


def test_only_the_subclass_gets_the_429_headers() -> None:
    from commerce_identity.rate_limit import RateLimitedError

    app = create_app(make_settings())

    @app.get("/probe-limited")
    async def limited() -> None:
        raise RateLimitedError(12)

    with TestClient(app) as client:
        response = client.get("/probe-limited")
    assert_rate_limited(response, 12)


# --- device cookies: someone else's wrong passwords cannot lock the owner out ------------


@contextmanager
def stranger(harness: Harness) -> Iterator[None]:
    """Requests from another browser: no cookies, then the owner's jar comes back."""
    owner = harness.client.cookies
    harness.client.cookies = httpx.Cookies()
    try:
        yield
    finally:
        harness.client.cookies = owner


def device_cookie(response) -> str:
    cookies = response.headers.get_list("set-cookie")
    found = [value for value in cookies if value.startswith("loginDevice=")]
    assert len(found) == 1, cookies
    return found[0]


def test_a_browser_that_signed_in_before_is_not_locked_out_by_others(harness) -> None:
    assert harness.login(password=PASSWORD).status_code == 200
    with stranger(harness):
        for _ in range(10):
            assert harness.login().status_code == 401
        assert harness.login(password=PASSWORD).status_code == 429
    # The owner's browser has its own counter: the right password still signs in.
    assert harness.login(password=PASSWORD).status_code == 200


def test_a_known_browser_still_has_a_limit_of_its_own(harness) -> None:
    assert harness.login(password=PASSWORD).status_code == 200
    for _ in range(10):
        assert harness.login().status_code == 401
    assert_rate_limited(harness.login(), 900)
    # Its wrong passwords went to its own counter, not to the shared one.
    with stranger(harness):
        assert harness.login().status_code == 401


def test_the_device_cookie_is_ignored_for_another_account(harness) -> None:
    harness.fake.users["second@example.com"] = (PASSWORD, "ACTIVE")
    assert harness.login(password=PASSWORD).status_code == 200
    with stranger(harness):
        for _ in range(10):
            harness.login("second@example.com")
    # A cookie earned on user@ gives no way around the shared counter of second@.
    assert harness.login("second@example.com", PASSWORD).status_code == 429


def test_a_forged_or_foreign_device_cookie_counts_as_none(harness) -> None:
    for _ in range(10):
        harness.login()
    for value in ("forged", "A" * 60):
        harness.client.cookies.set("loginDevice", value, path=LOGIN)
        assert harness.login(password=PASSWORD).status_code == 429
        harness.client.cookies.clear()


def test_the_device_cookie_is_sealed_http_only_and_kept_to_the_login_path(harness) -> None:
    first = harness.login(password=PASSWORD)
    cookie = device_cookie(first)
    lowered = cookie.lower()
    assert "httponly" in lowered and "samesite=lax" in lowered
    assert "path=/api/v1/auth/login" in lowered and "max-age=15552000" in lowered
    assert "user@example.com" not in cookie and "user%40example.com" not in cookie
    devices = harness.client.app.state.rate_limits.devices
    value = cookie.split(";", 1)[0].split("=", 1)[1]
    payload = devices.cipher.unseal("loginDevice", value)
    # A later sign-in from the same browser keeps its device id.
    again = device_cookie(harness.login(password=PASSWORD)).split(";", 1)[0].split("=", 1)[1]
    assert devices.cipher.unseal("loginDevice", again)["dev"] == payload["dev"]
    assert harness.login().status_code == 401
    assert "loginDevice" not in str(harness.login().headers.get_list("set-cookie"))


def test_device_cookies_work_without_the_oauth_cookie_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = Clock()
    app = create_app(make_settings(oauth_cookie_secret=None), clock=clock)
    install_fakes(monkeypatch, app)
    with TestClient(app) as owner, TestClient(app) as attacker:
        body = {"email": "user@example.com", "password": PASSWORD}
        assert owner.post(LOGIN, json=body).status_code == 200
        for _ in range(11):
            attacker.post(LOGIN, json={**body, "password": "x" * 8})
        assert owner.post(LOGIN, json=body).status_code == 200
