"""Google sign-in, linking and GET /users/me/identities (AT-27, AT-28).

A fake Google answers the token endpoint and the JWKS through ``httpx.MockTransport``; it
checks the PKCE verifier and the client credentials like the real one. The database tests
need ``--run-postgres``.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import asyncio
import base64
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from pydantic import SecretStr
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    PEM,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity import google_service
from commerce_identity.google_id_tokens import GOOGLE_JWKS_URL
from commerce_identity.google_oauth import GOOGLE_TOKEN_ENDPOINT, code_challenge
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

ORIGIN = "http://localhost:3100"
CLIENT_ID = "client-id.apps.googleusercontent.com"
CLIENT_SECRET = "client-secret-value"
REDIRECT_URI = "http://localhost:3100/api/v1/auth/google/callback"
COOKIE_SECRET = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip("=")
START = "/api/v1/auth/google/start"
CALLBACK = "/api/v1/auth/google/callback"
LINK_BEGIN = "/api/v1/auth/google/link/begin"
IDENTITIES = "/api/v1/users/me/identities"
KEY_ID = "fake-google-key"
GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
GOOGLE_EMAIL = "new.person@example.com"


class FakeGoogle:
    """Token endpoint and JWKS. ``token_mode`` and ``jwks_mode`` break them on purpose."""

    def __init__(self) -> None:
        self.codes: dict[str, tuple[str, str]] = {}
        self.token_mode = "ok"
        self.jwks_mode = "ok"
        self.requests: list[httpx.Request] = []

    def attach(self, auth) -> None:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self.handle))
        auth.google_client._http = client
        auth.google_verifier._http = client

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url == GOOGLE_JWKS_URL:
            if self.jwks_mode == "down":
                return httpx.Response(500)
            jwk = RSAAlgorithm.to_jwk(GOOGLE_KEY.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [{**jwk, "kid": KEY_ID, "alg": "RS256"}]})
        assert url == GOOGLE_TOKEN_ENDPOINT, url
        if self.token_mode == "network":
            raise httpx.ConnectError("unreachable", request=request)
        if self.token_mode == "500":
            return httpx.Response(500)
        form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
        issued = self.codes.pop(form.get("code", ""), None)
        valid = (
            issued is not None
            and form.get("grant_type") == "authorization_code"
            and form.get("client_id") == CLIENT_ID
            and form.get("client_secret") == CLIENT_SECRET
            and form.get("redirect_uri") == REDIRECT_URI
            and code_challenge(form.get("code_verifier", "")) == issued[0]
        )
        if not valid:
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"id_token": issued[1], "access_token": "google-token"})

    def issue(self, params: dict[str, str], *, sub="google-sub-1", email=GOOGLE_EMAIL, **claims):
        """An authorization code for the flow that ``params`` came from."""
        now = time.time()
        body = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": sub,
            "iat": int(now),
            "exp": int(now) + 300,
            "nonce": params["nonce"],
            "email": email,
            "email_verified": True,
            "name": "Google Person",
            **claims,
        }
        body = {key: value for key, value in body.items() if value is not None}
        token = jwt.encode(body, GOOGLE_KEY, algorithm="RS256", headers={"kid": KEY_ID})
        code = f"code-{uuid4().hex}"
        self.codes[code] = (params["code_challenge"], token)
        return code


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class Env:
    def __init__(self, client, database, clock, fake, app) -> None:
        self.client, self.database, self.clock, self.fake, self.app = (
            client,
            database,
            clock,
            fake,
            app,
        )


def google_settings(database=None, **overrides) -> Settings:
    values = {
        "auth_trusted_origins": ORIGIN,
        "google_client_id": CLIENT_ID,
        "google_client_secret": SecretStr(CLIENT_SECRET),
        "google_redirect_uri": REDIRECT_URI,
        "oauth_cookie_secret": SecretStr(COOKIE_SECRET),
        **overrides,
    }
    if database is None:
        return Settings(_env_file=None, jwt_private_key_pem=SecretStr(PEM), **values)
    return make_settings(database, **values)


@pytest.fixture
def google(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, fake = Clock(), FakeGoogle()
    app = create_app(google_settings(identity_database), clock=clock)
    with TestClient(app) as client:
        fake.attach(app.state.auth)
        yield Env(client, identity_database, clock, fake, app)


def query_of(response) -> dict[str, str]:
    return {key: v[0] for key, v in parse_qs(urlsplit(response.headers["location"]).query).items()}


def begin(env, *, intent="login", display="popup"):
    response = env.client.get(
        START, params={"intent": intent, "display": display}, follow_redirects=False
    )
    return response, (query_of(response) if response.status_code == 302 else {})


def callback(env, **kwargs):
    params = {key: value for key, value in kwargs.items() if key != "user_agent"}
    headers = {"User-Agent": kwargs["user_agent"]} if "user_agent" in kwargs else {}
    return env.client.get(CALLBACK, params=params, headers=headers, follow_redirects=False)


def run_flow(env, *, intent="login", display="popup", state=None, user_agent=None, **identity):
    """start, then the callback Google would send the browser to."""
    response, params = begin(env, intent=intent, display=display)
    assert response.status_code == 302, response.text
    code = env.fake.issue(params, **identity)
    extra = {"user_agent": user_agent} if user_agent else {}
    return callback(env, code=code, state=state or params["state"], **extra)


def popup_message(response) -> dict:
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    return json.loads(re.search(r"var m=(\{.*?\});", response.text).group(1))


def error_code(response) -> str:
    message = popup_message(response)
    assert message["status"] == "error", message
    return message["code"]


def set_cookies(response) -> dict[str, list[str]]:
    result = {}
    for header in response.headers.get_list("set-cookie"):
        first, *attributes = [part.strip().lower() for part in header.split(";")]
        result[first.partition("=")[0]] = [first.partition("=")[2], *attributes]
    return result


def password_login(env, *, email="user@example.com", **user):
    user_id = insert_user(env.database, email=email, **user)
    env.client.cookies.clear()
    response = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return user_id, response.json()["accessToken"]


def link_begin(env, access, *, password=PASSWORD, origin=ORIGIN):
    headers = {"Authorization": f"Bearer {access}"}
    if origin is not None:
        headers["Origin"] = origin
    return env.client.post(LINK_BEGIN, json={"password": password}, headers=headers)


def users(env):
    return sql(env.database, "SELECT * FROM commerce_identity.users ORDER BY created_at")


def identities_rows(env):
    return sql(env.database, "SELECT * FROM commerce_identity.user_identities")


def sessions(env):
    return sql(env.database, "SELECT * FROM commerce_identity.refresh_sessions")


def assert_nothing_created(env, *, users_count=0):
    assert len(users(env)) == users_count
    assert identities_rows(env) == []
    assert sessions(env) == []


# --- start --------------------------------------------------------------------------------


@pytest.mark.integration
def test_start_redirects_to_google_with_pkce_state_and_nonce(google):
    response, params = begin(google)
    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == (
        "https://accounts.google.com/o/oauth2/v2/auth"
    )
    assert params["client_id"] == CLIENT_ID
    assert params["redirect_uri"] == REDIRECT_URI
    assert (params["response_type"], params["scope"]) == ("code", "openid email profile")
    assert params["code_challenge_method"] == "S256"
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", params["state"])
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", params["nonce"])
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", params["code_challenge"])
    assert CLIENT_SECRET not in response.headers["location"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.integration
def test_start_sets_one_encrypted_short_lived_cookie(google):
    response, params = begin(google)
    cookies = set_cookies(response)
    assert set(cookies) == {"googleoauth"}
    value, *attributes = next(iter(cookies.values()))
    assert {"httponly", "samesite=lax", "path=/api/v1/auth/google", "max-age=600"} <= set(
        attributes
    )
    assert "secure" not in attributes
    for secret in (params["state"], params["nonce"], params["code_challenge"]):
        assert secret.lower() not in value


@pytest.mark.integration
def test_every_start_uses_fresh_random_values(google):
    first = begin(google)[1]
    second = begin(google)[1]
    for key in ("state", "nonce", "code_challenge"):
        assert first[key] != second[key]


@pytest.mark.integration
def test_cookie_is_secure_when_configured(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    app = create_app(google_settings(identity_database, refresh_cookie_secure=True), clock=Clock())
    with TestClient(app) as client:
        response = client.get(START, follow_redirects=False)
    assert "secure" in next(iter(set_cookies(response).values()))


@pytest.mark.integration
@pytest.mark.parametrize(
    "params",
    [
        {"intent": "signup"},
        {"intent": ""},
        {"display": "iframe"},
        {"display": ""},
        {"intent": "LOGIN"},
    ],
)
def test_start_rejects_values_outside_the_lists(google, params):
    response = google.client.get(START, params=params, follow_redirects=False)
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert "set-cookie" not in response.headers


@pytest.mark.integration
def test_start_for_a_link_needs_a_valid_ticket(google):
    response = google.client.get(START, params={"intent": "link"}, follow_redirects=False)
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert "set-cookie" not in response.headers

    google.client.cookies.clear()
    forged = google.client.get(
        START,
        params={"intent": "link"},
        headers={"Cookie": "googleLinkTicket=not-a-real-ticket"},
        follow_redirects=False,
    )
    assert forged.status_code == 400


@pytest.mark.integration
def test_a_ticket_sealed_as_the_other_cookie_is_refused(google):
    cipher = google.app.state.auth.cookie_cipher
    wrong_name = cipher.seal("googleOAuth", {"uid": str(uuid4())}, ttl=timedelta(minutes=5))
    response = google.client.get(
        START,
        params={"intent": "link"},
        headers={"Cookie": f"googleLinkTicket={wrong_name}"},
        follow_redirects=False,
    )
    assert response.status_code == 400


# --- callback: login and registration -------------------------------------------------------


@pytest.mark.integration
def test_new_google_account_is_created_and_signed_in(google):
    response = run_flow(google, user_agent="GoogleBrowser/1.0")
    assert popup_message(response) == {"type": "google-auth", "status": "success"}

    (user,) = users(google)
    assert user["email"] == GOOGLE_EMAIL
    assert user["password_hash"] is None
    assert (user["full_name"], user["role"], user["status"]) == (
        "Google Person",
        "CUSTOMER",
        "ACTIVE",
    )
    (identity,) = identities_rows(google)
    assert (identity["provider"], identity["provider_subject"]) == ("GOOGLE", "google-sub-1")
    assert (identity["user_id"], identity["provider_email"]) == (user["id"], GOOGLE_EMAIL)
    (session,) = sessions(google)
    assert session["user_id"] == user["id"]
    assert session["user_agent"] == "GoogleBrowser/1.0"
    assert session["revoked_at"] is None


@pytest.mark.integration
def test_login_sets_the_refresh_cookie_that_refresh_then_accepts(google):
    response = run_flow(google)
    cookie = set_cookies(response)["refreshtoken"]
    assert {"httponly", "samesite=lax", "path=/api/v1/auth", "max-age=604800"} <= set(cookie[1:])
    assert "secure" not in cookie

    refreshed = google.client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
    assert refreshed.status_code == 200
    assert refreshed.json()["user"]["email"] == GOOGLE_EMAIL
    me = google.client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {refreshed.json()['accessToken']}"},
    )
    assert me.json()["role"] == "CUSTOMER"


@pytest.mark.integration
def test_result_page_is_not_cached_and_hides_the_referrer(google):
    response = run_flow(google)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    policy = response.headers["content-security-policy"]
    script = re.search(r"<script>(.*)</script>", response.text).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in policy


@pytest.mark.integration
def test_callback_clears_both_oauth_cookies(google):
    response = run_flow(google)
    cookies = set_cookies(response)
    for name in ("googleoauth", "googlelinkticket"):
        value, *attributes = cookies[name]
        assert value in ('""', "")
        assert "max-age=0" in attributes
        assert "path=/api/v1/auth/google" in attributes
    assert google.client.cookies.get("googleOAuth") is None


@pytest.mark.integration
def test_signing_in_again_reuses_the_account_and_opens_a_new_family(google):
    run_flow(google)
    second = run_flow(google)
    assert popup_message(second)["status"] == "success"
    assert len(users(google)) == 1
    assert len(identities_rows(google)) == 1
    rows = sessions(google)
    assert len(rows) == 2
    assert len({row["family_id"] for row in rows}) == 2


@pytest.mark.integration
def test_the_subject_identifies_the_account_not_the_email(google):
    run_flow(google, email="first@example.com")
    again = run_flow(google, email="renamed@example.com")
    assert popup_message(again)["status"] == "success"
    assert [user["email"] for user in users(google)] == ["first@example.com"]


@pytest.mark.integration
@pytest.mark.parametrize(
    ("name", "email", "expected"),
    [
        (None, "Local.Part@Example.com", "Local.Part"),
        ("   ", "someone@example.com", "someone"),
        ("  Trim Me  ", "t@example.com", "Trim Me"),
        ("x" * 200, "t@example.com", "x" * 150),
    ],
)
def test_full_name_comes_from_the_name_claim_then_the_email(google, name, email, expected):
    run_flow(google, name=name, email=email)
    assert users(google)[0]["full_name"] == expected
    assert users(google)[0]["email"] == email.lower()


@pytest.mark.integration
def test_a_name_that_cannot_be_derived_fails_without_creating_anything(google):
    response = run_flow(google, name=None, email="@example.com")
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_an_email_that_already_has_an_account_is_not_merged(google):
    existing = insert_user(google.database, email="user@example.com")
    response = run_flow(google, email="User@Example.com")
    assert error_code(response) == "ACCOUNT_LINK_REQUIRED"
    assert "refreshtoken" not in set_cookies(response)
    assert [row["id"] for row in users(google)] == [existing]
    assert identities_rows(google) == []
    assert sessions(google) == []


@pytest.mark.integration
def test_a_disabled_linked_account_gets_the_generic_failure(google):
    run_flow(google)
    sql(google.database, "UPDATE commerce_identity.users SET status = 'DISABLED'")
    sql(google.database, "TRUNCATE commerce_identity.refresh_sessions")
    response = run_flow(google)
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert "refreshtoken" not in set_cookies(response)
    assert sessions(google) == []


@pytest.mark.integration
def test_unverified_google_email_is_reported_and_creates_nothing(google):
    response = run_flow(google, email_verified=False)
    assert error_code(response) == "GOOGLE_EMAIL_UNVERIFIED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_two_simultaneous_first_logins_make_one_account(google):
    flows = []
    for _ in range(2):
        google.client.cookies.clear()
        _, params = begin(google)
        cookie = google.client.cookies.get("googleOAuth")
        flows.append((params, cookie))
    google.client.cookies.clear()

    def finish(flow):
        params, cookie = flow
        code = google.fake.issue(params)
        return google.client.get(
            CALLBACK,
            params={"code": code, "state": params["state"]},
            headers={"Cookie": f"googleOAuth={cookie}"},
            follow_redirects=False,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(finish, flows))
    assert [popup_message(result)["status"] for result in results] == ["success", "success"]
    assert len(users(google)) == 1
    assert len(identities_rows(google)) == 1
    assert len(sessions(google)) == 2


# --- callback: everything that must fail ----------------------------------------------------


@pytest.mark.integration
def test_a_wrong_state_is_refused(google):
    response = run_flow(google, state="x" * 43)
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_missing_code_or_state_and_google_errors_are_refused(google):
    _, params = begin(google)
    assert error_code(callback(google, state=params["state"])) == "GOOGLE_AUTH_FAILED"
    _, params = begin(google)
    assert error_code(callback(google, code="abc")) == "GOOGLE_AUTH_FAILED"
    _, params = begin(google)
    denied = callback(google, error="access_denied", state=params["state"], code="abc")
    assert error_code(denied) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_a_callback_without_the_cookie_is_refused(google):
    _, params = begin(google)
    code = google.fake.issue(params)
    google.client.cookies.clear()
    response = callback(google, code=code, state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_a_forged_or_foreign_cookie_is_refused(google):
    _, params = begin(google)
    code = google.fake.issue(params)
    cipher = google.app.state.auth.cookie_cipher
    foreign = cipher.seal("googleLinkTicket", {"uid": str(uuid4())}, ttl=timedelta(minutes=5))
    for cookie in ("garbage", foreign, ""):
        google.client.cookies.clear()
        response = google.client.get(
            CALLBACK,
            params={"code": code, "state": params["state"]},
            headers={"Cookie": f"googleOAuth={cookie}"},
            follow_redirects=False,
        )
        assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


def sealed_flow(google, **change):
    """Run the callback with a hand-sealed googleOAuth cookie whose PKCE verifier is valid."""
    _, params = begin(google)
    verifier = "v" * 43
    code = google.fake.issue({**params, "code_challenge": code_challenge(verifier)})
    payload = {
        "state": params["state"],
        "nonce": params["nonce"],
        "verifier": verifier,
        "intent": "login",
        "display": "popup",
        **change,
    }
    payload = {key: value for key, value in payload.items() if value is not None}
    sealed = google.app.state.auth.cookie_cipher.seal(
        "googleOAuth", payload, ttl=timedelta(minutes=5)
    )
    google.client.cookies.clear()
    return google.client.get(
        CALLBACK,
        params={"code": code, "state": params["state"]},
        headers={"Cookie": f"googleOAuth={sealed}"},
        follow_redirects=False,
    )


@pytest.mark.integration
def test_a_hand_sealed_cookie_of_the_right_shape_works(google):
    assert popup_message(sealed_flow(google))["status"] == "success"


@pytest.mark.integration
@pytest.mark.parametrize(
    "change",
    [
        {"intent": "admin"},
        {"display": "iframe"},
        {"intent": "link"},  # a link flow with no user id
        {"intent": "link", "uid": "not-a-uuid"},
        {"state": 5},
        {"nonce": None},
    ],
)
def test_a_cookie_with_an_unexpected_shape_is_refused(google, change):
    assert error_code(sealed_flow(google, **change)) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_an_expired_cookie_is_refused(google):
    _, params = begin(google)
    code = google.fake.issue(params)
    google.clock.now = NOW + timedelta(minutes=10, seconds=1)
    response = callback(google, code=code, state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_a_cookie_still_valid_at_the_last_second_is_accepted(google):
    _, params = begin(google)
    code = google.fake.issue(params)
    google.clock.now = NOW + timedelta(minutes=9, seconds=59)
    assert popup_message(callback(google, code=code, state=params["state"]))["status"] == "success"


@pytest.mark.integration
@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "another-nonce"},
        {"aud": "someone-elses-client"},
        {"iss": "https://evil.example.com"},
        {"exp": 1},
        {"sub": None},
        {"email": None},
    ],
)
def test_an_id_token_that_does_not_check_out_is_refused(google, claims):
    response = run_flow(google, **claims)
    assert error_code(response) in {"GOOGLE_AUTH_FAILED", "GOOGLE_EMAIL_UNVERIFIED"}
    assert_nothing_created(google)


@pytest.mark.integration
def test_an_id_token_signed_by_another_key_is_refused(google):
    _, params = begin(google)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": "s",
            "iat": now,
            "exp": now + 300,
            "nonce": params["nonce"],
            "email": GOOGLE_EMAIL,
            "email_verified": True,
        },
        other,
        algorithm="RS256",
        headers={"kid": KEY_ID},
    )
    google.fake.codes["forged"] = (params["code_challenge"], token)
    response = callback(google, code="forged", state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_a_code_cannot_be_used_twice(google):
    _, params = begin(google)
    code = google.fake.issue(params)
    first = callback(google, code=code, state=params["state"])
    assert popup_message(first)["status"] == "success"
    _, again = begin(google)
    reused = callback(google, code=code, state=again["state"])
    assert error_code(reused) == "GOOGLE_AUTH_FAILED"
    assert len(users(google)) == 1


@pytest.mark.integration
def test_the_pkce_verifier_must_belong_to_the_flow(google):
    _, params = begin(google)
    cookie = google.client.cookies.get("googleOAuth")
    _, other = begin(google)
    code = google.fake.issue(other)  # the challenge of another flow
    google.client.cookies.clear()
    response = google.client.get(
        CALLBACK,
        params={"code": code, "state": params["state"]},
        headers={"Cookie": f"googleOAuth={cookie}"},
        follow_redirects=False,
    )
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["500", "network"])
def test_google_being_down_is_reported_like_any_failed_sign_in(google, mode):
    google.fake.token_mode = mode
    response = run_flow(google)
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_unavailable_signing_keys_are_reported_like_any_failed_sign_in(google):
    google.fake.jwks_mode = "down"
    assert error_code(run_flow(google)) == "GOOGLE_AUTH_FAILED"
    assert_nothing_created(google)


@pytest.mark.integration
def test_no_google_token_is_stored_or_returned(google):
    response = run_flow(google)
    assert "google-token" not in response.text
    assert all("google-token" not in header for header in response.headers.values())
    tables = ["users", "user_identities", "refresh_sessions"]
    dump = "".join(
        str(sql(google.database, f"SELECT * FROM commerce_identity.{t}")) for t in tables
    )
    assert "google-token" not in dump
    assert CLIENT_SECRET not in dump


# --- display=redirect -----------------------------------------------------------------------


@pytest.mark.integration
def test_redirect_display_sends_the_browser_back_with_the_result(google):
    response = run_flow(google, display="redirect")
    assert response.status_code == 302
    assert response.headers["location"] == "/login?google=success"
    assert "refreshtoken" in set_cookies(response)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"


@pytest.mark.integration
def test_redirect_display_reports_errors_by_code(google):
    insert_user(google.database, email="user@example.com")
    response = run_flow(google, display="redirect", email="user@example.com")
    assert response.status_code == 302
    assert response.headers["location"] == "/login?google=error&code=ACCOUNT_LINK_REQUIRED"
    assert "refreshtoken" not in set_cookies(response)


@pytest.mark.integration
def test_redirect_target_comes_only_from_configuration(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = google_settings(identity_database, google_result_redirect_path="/auth/done")
    env_clock, fake = Clock(), FakeGoogle()
    app = create_app(settings, clock=env_clock)
    with TestClient(app) as client:
        fake.attach(app.state.auth)
        env = Env(client, identity_database, env_clock, fake, app)
        response = run_flow(env, display="redirect")
        # A request that tries to choose the target changes nothing.
        _, params = begin(env, display="redirect")
        code = fake.issue(params, sub="other-sub", email="other@example.com")
        hostile = client.get(
            CALLBACK,
            params={"code": code, "state": params["state"], "next": "https://evil.example.com"},
            follow_redirects=False,
        )
    assert response.headers["location"] == "/auth/done?google=success"
    assert hostile.headers["location"] == "/auth/done?google=success"


@pytest.mark.integration
def test_a_callback_without_a_readable_cookie_falls_back_to_the_popup_page(google):
    response = callback(google, code="abc", state="def")
    assert error_code(response) == "GOOGLE_AUTH_FAILED"


# --- linking ----------------------------------------------------------------------------------


@pytest.mark.integration
def test_link_begin_issues_a_short_lived_ticket(google):
    _, access = password_login(google)
    response = link_begin(google, access)
    assert response.status_code == 204
    assert response.content == b""
    cookie = set_cookies(response)["googlelinkticket"]
    assert {"httponly", "samesite=lax", "path=/api/v1/auth/google", "max-age=300"} <= set(
        cookie[1:]
    )
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.integration
def test_the_whole_link_flow_attaches_google_to_the_signed_in_user(google):
    user_id, access = password_login(google)
    sessions_before = len(sessions(google))
    assert link_begin(google, access).status_code == 204
    response = run_flow(google, intent="link", email="User@Example.com", sub="linked-sub")
    assert popup_message(response) == {"type": "google-auth", "status": "success"}
    assert "refreshtoken" not in set_cookies(response)
    assert len(sessions(google)) == sessions_before
    (identity,) = identities_rows(google)
    assert (identity["user_id"], identity["provider_subject"]) == (user_id, "linked-sub")
    assert identity["provider_email"] == "user@example.com"
    assert len(users(google)) == 1

    listing = google.client.get(IDENTITIES, headers={"Authorization": f"Bearer {access}"})
    assert listing.json() == {
        "hasPassword": True,
        "identities": [{"provider": "GOOGLE", "email": "user@example.com"}],
    }
    # From now on that Google account signs the same user in.
    google.client.cookies.clear()
    again = run_flow(google, sub="linked-sub", email="user@example.com")
    assert popup_message(again)["status"] == "success"
    assert len(users(google)) == 1


@pytest.mark.integration
def test_link_with_redirect_display_reports_the_result_in_the_query(google):
    _, access = password_login(google)
    link_begin(google, access)
    response = run_flow(google, intent="link", display="redirect", email="user@example.com")
    assert response.headers["location"] == "/login?google=success"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("kwargs", "status", "code"),
    [
        ({"password": "wrong password"}, 403, "REAUTH_FAILED"),
        ({"password": "x" * 129}, 400, "VALIDATION_ERROR"),
        ({"password": ""}, 400, "VALIDATION_ERROR"),
        ({"origin": None}, 403, "FORBIDDEN"),
        ({"origin": "http://evil.example.com"}, 403, "FORBIDDEN"),
    ],
)
def test_link_begin_refuses_bad_requests_without_a_ticket(google, kwargs, status, code):
    _, access = password_login(google)
    response = link_begin(google, access, **kwargs)
    assert response.status_code == status
    assert response.json()["code"] == code
    assert "set-cookie" not in response.headers


@pytest.mark.integration
def test_link_begin_needs_a_valid_access_token(google):
    for authorization in (None, "Bearer nonsense", "Basic abc"):
        headers = {"Origin": ORIGIN}
        if authorization:
            headers["Authorization"] = authorization
        response = google.client.post(LINK_BEGIN, json={"password": PASSWORD}, headers=headers)
        assert response.status_code == 401
        assert response.json()["code"] == "AUTH_INVALID"
        assert "set-cookie" not in response.headers


@pytest.mark.integration
def test_link_begin_rejects_unknown_body_fields(google):
    _, access = password_login(google)
    response = google.client.post(
        LINK_BEGIN,
        json={"password": PASSWORD, "email": "other@example.com"},
        headers={"Authorization": f"Bearer {access}", "Origin": ORIGIN},
    )
    assert response.status_code == 400


@pytest.mark.integration
def test_an_account_without_a_password_cannot_start_a_link(google):
    google.client.cookies.clear()
    run_flow(google)
    sign_in = google.client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
    access = sign_in.json()["accessToken"]
    response = link_begin(google, access)
    assert response.status_code == 403
    assert response.json()["code"] == "REAUTH_FAILED"


@pytest.mark.integration
def test_a_disabled_user_cannot_start_a_link(google):
    user_id, access = password_login(google)
    sql(google.database, "UPDATE commerce_identity.users SET status = 'DISABLED'")
    response = link_begin(google, access)
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert "set-cookie" not in response.headers


@pytest.mark.integration
def test_the_google_email_must_match_the_account_email(google):
    _, access = password_login(google)
    link_begin(google, access)
    response = run_flow(google, intent="link", email="someone.else@example.com")
    assert error_code(response) == "GOOGLE_EMAIL_MISMATCH"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_a_google_account_of_another_user_cannot_be_taken(google):
    run_flow(google, sub="taken-sub", email="owner@example.com")
    google.client.cookies.clear()
    _, access = password_login(google, email="user@example.com")
    link_begin(google, access)
    response = run_flow(google, intent="link", sub="taken-sub", email="user@example.com")
    assert error_code(response) == "GOOGLE_IDENTITY_TAKEN"
    assert len(identities_rows(google)) == 1


@pytest.mark.integration
def test_a_taken_google_account_is_reported_before_an_email_mismatch(google):
    run_flow(google, sub="taken-sub", email="owner@example.com")
    google.client.cookies.clear()
    _, access = password_login(google, email="user@example.com")
    link_begin(google, access)
    response = run_flow(google, intent="link", sub="taken-sub", email="someone.else@example.com")
    assert error_code(response) == "GOOGLE_IDENTITY_TAKEN"


@pytest.mark.integration
def test_two_simultaneous_links_for_one_user_attach_only_one(google, monkeypatch):
    _, access = password_login(google)
    link_begin(google, access)
    ticket = google.client.cookies.get("googleLinkTicket")
    flows = []
    for sub in ("first-sub", "second-sub"):
        _, params = begin(google, intent="link")
        flows.append((params, google.client.cookies.get("googleOAuth"), sub))
    google.client.cookies.clear()

    # Hold both requests after they read the user and before either looks for a link, so
    # both pass the "already linked" check and the unique index decides.
    barrier = asyncio.Barrier(2)
    original = google_service._user_by_id

    async def gated(session, user_id):
        user = await original(session, user_id)
        await asyncio.wait_for(barrier.wait(), timeout=10)
        return user

    monkeypatch.setattr(google_service, "_user_by_id", gated)

    def finish(flow):
        params, cookie, sub = flow
        code = google.fake.issue(params, sub=sub, email="user@example.com")
        return google.client.get(
            CALLBACK,
            params={"code": code, "state": params["state"]},
            headers={"Cookie": f"googleOAuth={cookie}; googleLinkTicket={ticket}"},
            follow_redirects=False,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(finish, flows))
    messages = sorted(popup_message(result)["status"] for result in results)
    assert messages == ["error", "success"]
    assert {error_code(r) for r in results if popup_message(r)["status"] == "error"} == {
        "GOOGLE_ALREADY_LINKED"
    }
    assert len(identities_rows(google)) == 1


@pytest.mark.integration
def test_a_user_can_link_only_one_google_account(google):
    _, access = password_login(google)
    link_begin(google, access)
    run_flow(google, intent="link", sub="first-sub", email="user@example.com")
    link_begin(google, access)
    second = run_flow(google, intent="link", sub="second-sub", email="user@example.com")
    assert error_code(second) == "GOOGLE_ALREADY_LINKED"
    link_begin(google, access)
    same = run_flow(google, intent="link", sub="first-sub", email="user@example.com")
    assert error_code(same) == "GOOGLE_ALREADY_LINKED"
    assert len(identities_rows(google)) == 1


@pytest.mark.integration
def test_the_link_callback_needs_the_ticket(google):
    _, access = password_login(google)
    link_begin(google, access)
    _, params = begin(google, intent="link")
    code = google.fake.issue(params, email="user@example.com")
    google.client.cookies.delete("googleLinkTicket", path="/api/v1/auth/google")
    response = callback(google, code=code, state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_the_ticket_must_belong_to_the_user_of_the_flow(google):
    user_id, access = password_login(google)
    other_id = insert_user(google.database, email="other@example.com")
    link_begin(google, access)
    _, params = begin(google, intent="link")
    code = google.fake.issue(params, email="user@example.com")
    cipher = google.app.state.auth.cookie_cipher
    swapped = cipher.seal("googleLinkTicket", {"uid": str(other_id)}, ttl=timedelta(minutes=5))
    oauth = google.client.cookies.get("googleOAuth")
    google.client.cookies.clear()
    response = google.client.get(
        CALLBACK,
        params={"code": code, "state": params["state"]},
        headers={"Cookie": f"googleOAuth={oauth}; googleLinkTicket={swapped}"},
        follow_redirects=False,
    )
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_an_expired_ticket_is_refused_at_the_callback(google):
    _, access = password_login(google)
    link_begin(google, access)
    _, params = begin(google, intent="link")
    code = google.fake.issue(params, email="user@example.com")
    google.clock.now = NOW + timedelta(minutes=5, seconds=1)
    response = callback(google, code=code, state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_a_user_disabled_during_the_flow_cannot_link(google):
    _, access = password_login(google)
    link_begin(google, access)
    _, params = begin(google, intent="link")
    code = google.fake.issue(params, email="user@example.com")
    sql(google.database, "UPDATE commerce_identity.users SET status = 'DISABLED'")
    response = callback(google, code=code, state=params["state"])
    assert error_code(response) == "GOOGLE_AUTH_FAILED"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_an_unverified_google_email_cannot_link(google):
    _, access = password_login(google)
    link_begin(google, access)
    response = run_flow(google, intent="link", email="user@example.com", email_verified=False)
    assert error_code(response) == "GOOGLE_EMAIL_UNVERIFIED"
    assert identities_rows(google) == []


@pytest.mark.integration
def test_a_ticket_cannot_turn_a_login_into_a_link(google):
    user_id, access = password_login(google)
    link_begin(google, access)
    response = run_flow(google, intent="login", sub="login-sub", email="user@example.com")
    assert error_code(response) == "ACCOUNT_LINK_REQUIRED"
    assert identities_rows(google) == []


# --- GET /users/me/identities -----------------------------------------------------------------


@pytest.mark.integration
def test_identities_of_a_password_account_without_google(google):
    _, access = password_login(google)
    response = google.client.get(IDENTITIES, headers={"Authorization": f"Bearer {access}"})
    assert response.status_code == 200
    assert response.json() == {"hasPassword": True, "identities": []}
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.integration
def test_identities_of_a_google_only_account(google):
    run_flow(google)
    access = google.client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN}).json()[
        "accessToken"
    ]
    response = google.client.get(IDENTITIES, headers={"Authorization": f"Bearer {access}"})
    assert response.json() == {
        "hasPassword": False,
        "identities": [{"provider": "GOOGLE", "email": GOOGLE_EMAIL}],
    }


@pytest.mark.integration
def test_identities_need_a_valid_access_token(google):
    for authorization in (None, "Bearer nonsense"):
        headers = {"Authorization": authorization} if authorization else {}
        response = google.client.get(IDENTITIES, headers=headers)
        assert response.status_code == 401
        assert response.json()["code"] == "AUTH_INVALID"


@pytest.mark.integration
def test_identities_never_show_another_users_links(google):
    run_flow(google, sub="someone", email="owner@example.com")
    google.client.cookies.clear()
    _, access = password_login(google, email="user@example.com")
    response = google.client.get(IDENTITIES, headers={"Authorization": f"Bearer {access}"})
    assert response.json()["identities"] == []


@pytest.mark.integration
def test_a_disabled_user_still_gets_the_listing_like_users_me(google):
    _, access = password_login(google)
    sql(google.database, "UPDATE commerce_identity.users SET status = 'DISABLED'")
    response = google.client.get(IDENTITIES, headers={"Authorization": f"Bearer {access}"})
    assert response.status_code == 200


# --- configuration ----------------------------------------------------------------------------


def configured(database, **overrides):
    values = {
        "auth_trusted_origins": ORIGIN,
        "google_client_id": CLIENT_ID,
        "google_client_secret": SecretStr(CLIENT_SECRET),
        "google_redirect_uri": REDIRECT_URI,
        "oauth_cookie_secret": SecretStr(COOKIE_SECRET),
        **overrides,
    }
    return make_settings(database, **values)


@pytest.mark.integration
@pytest.mark.parametrize(
    "missing",
    ["google_client_id", "google_client_secret", "google_redirect_uri", "oauth_cookie_secret"],
)
def test_start_and_callback_are_unavailable_when_google_is_not_fully_configured(
    identity_database, missing
):
    app = create_app(configured(identity_database, **{missing: None}), clock=lambda: NOW)
    with TestClient(app) as client:
        for path in (START, CALLBACK):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 503, (missing, path)
            assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
            assert "set-cookie" not in response.headers


@pytest.mark.integration
def test_link_begin_is_unavailable_without_the_cookie_secret(identity_database):
    app = create_app(configured(identity_database, oauth_cookie_secret=None), clock=lambda: NOW)
    with TestClient(app) as client:
        response = client.post(
            LINK_BEGIN,
            json={"password": PASSWORD},
            headers={"Origin": ORIGIN, "Authorization": "Bearer x"},
        )
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


def test_the_app_still_starts_without_any_google_configuration():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.app.state.auth.google_client is None


def test_a_configured_but_invalid_redirect_uri_stops_the_service():
    app = create_app(google_settings(google_redirect_uri="not a url"))
    with pytest.raises(ValueError), TestClient(app):
        pass


@pytest.mark.parametrize("path", ["login", "//evil.com", "/a?b=c", "https://evil.com/"])
def test_an_invalid_result_path_is_a_settings_error(path):
    with pytest.raises(ValueError):
        Settings(_env_file=None, google_result_redirect_path=path)


def test_the_result_path_defaults_to_login():
    assert Settings(_env_file=None).google_result_redirect_path == "/login"
