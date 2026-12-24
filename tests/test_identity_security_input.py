"""Security tests for request input, account enumeration, information leaks, refresh-cookie
attributes and logs (AT-01, AT-02). They need ``--run-postgres``.

The tests on text the database cannot store (U+0000, lone surrogates) were written as strict
``xfail`` defects when the service answered them with a 500; the fix made them ordinary tests.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import json
import logging
import re
import statistics
import time

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_identity_admin_cli import invoke
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    PEM,
    identity_database,
    insert_user,
    make_settings,
    register_body,
    sql,
)
from test_identity_google_api import (  # noqa: F401
    CALLBACK,
    CLIENT_SECRET,
    COOKIE_SECRET,
    ORIGIN,
    START,
    begin,
    callback,
    error_code,
    google,
    link_begin,
    password_login,
    popup_message,
    run_flow,
)

from commerce_identity import auth_service
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/users/me"
JSON = {"Content-Type": "application/json"}
SEVEN_DAYS = 7 * 24 * 3600


@pytest.fixture
def api(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    app = create_app(settings, clock=lambda: NOW)
    # A server error is returned as the 500 response a client would see, not re-raised.
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, identity_database


def users_count(database) -> int:
    return sql(database, "SELECT count(*) AS n FROM commerce_identity.users")[0]["n"]


def shape(response):
    """Everything a client can compare, without the per-request id."""
    body = response.json() if response.content else None
    if isinstance(body, dict):
        body = {key: value for key, value in body.items() if key != "requestId"}
    headers = {k: v for k, v in response.headers.items() if k not in {"x-request-id"}}
    return response.status_code, body, headers


# =============================================================================================
# Account enumeration
# =============================================================================================


@pytest.mark.integration
def test_every_failed_login_looks_the_same(api):
    client, database = api
    insert_user(database, email="active@example.com")
    insert_user(database, email="google@example.com", password=None)
    insert_user(database, email="disabled@example.com", status="DISABLED")
    wrong = "not the password!"
    attempts = {
        "unknown email": ("nobody@example.com", wrong),
        "unknown email, real-looking password": ("nobody@example.com", PASSWORD),
        "wrong password": ("active@example.com", wrong),
        "wrong password, upper-case email": ("ACTIVE@Example.com", wrong),
        "password-less (Google-only) account": ("google@example.com", wrong),
        "password-less account, any password": ("google@example.com", PASSWORD),
        "disabled account, wrong password": ("disabled@example.com", wrong),
    }
    seen = {}
    for label, (email, password) in attempts.items():
        client.cookies.clear()
        response = client.post(LOGIN, json={"email": email, "password": password})
        assert response.status_code == 401, (label, response.text)
        assert "set-cookie" not in response.headers
        seen[label] = shape(response)
    reference = seen["unknown email"]
    assert reference[1] == {"code": "AUTH_INVALID", "message": "Invalid email or password"}
    for label, value in seen.items():
        assert value == reference, label


@pytest.mark.integration
def test_an_oversized_password_gets_the_same_answer_for_every_account(api):
    client, database = api
    insert_user(database, email="active@example.com")
    insert_user(database, email="disabled@example.com", status="DISABLED")
    answers = {
        email: shape(client.post(LOGIN, json={"email": email, "password": "x" * 129}))
        for email in ("active@example.com", "disabled@example.com", "nobody@example.com")
    }
    assert len({json.dumps(value, sort_keys=True) for value in answers.values()}) == 1
    assert next(iter(answers.values()))[0] == 400


@pytest.mark.integration
def test_only_someone_who_proves_the_password_learns_that_an_account_is_disabled(api):
    client, database = api
    insert_user(database, email="disabled@example.com", status="DISABLED")
    right = client.post(LOGIN, json={"email": "disabled@example.com", "password": PASSWORD})
    assert right.status_code == 403 and right.json()["code"] == "FORBIDDEN"
    assert "set-cookie" not in right.headers
    wrong = client.post(LOGIN, json={"email": "disabled@example.com", "password": "wrong password"})
    assert wrong.status_code == 401


@pytest.mark.integration
def test_a_duplicate_registration_reveals_only_that_the_email_exists(api):
    client, database = api
    insert_user(database, email="active@example.com")
    insert_user(database, email="disabled@example.com", status="DISABLED")
    insert_user(database, email="google@example.com", password=None)
    sql(
        database,
        "UPDATE commerce_identity.users SET role='ADMIN' WHERE email = 'active@example.com'",
    )
    answers = [
        shape(client.post(REGISTER, json=register_body(email=email, fullName="Someone")))
        for email in (
            "active@example.com",
            "disabled@example.com",
            "google@example.com",
            "ACTIVE@example.com",
        )
    ]
    assert all(answer == answers[0] for answer in answers)
    assert answers[0][0] == 409
    assert answers[0][1] == {"code": "CONFLICT", "message": "Email is already registered"}
    assert users_count(database) == 3


@pytest.mark.integration
def test_login_timing_is_recorded_not_asserted(api, record_property):
    """Timing differences are reported, never asserted: a timing test would be flaky."""
    client, database = api
    insert_user(database, email="active@example.com")
    insert_user(database, email="google@example.com", password=None)
    insert_user(database, email="disabled@example.com", status="DISABLED")
    cases = {
        "unknown": "nobody@example.com",
        "wrong-password": "active@example.com",
        "google-only": "google@example.com",
        "disabled-wrong-password": "disabled@example.com",
    }
    for label, email in cases.items():
        client.post(LOGIN, json={"email": email, "password": "warm up the pool"})
        samples = []
        for _ in range(6):
            started = time.perf_counter()
            response = client.post(LOGIN, json={"email": email, "password": "wrong password"})
            samples.append((time.perf_counter() - started) * 1000)
            assert response.status_code == 401
        median = round(statistics.median(samples), 1)
        record_property(f"login_median_ms_{label}", median)
        print(f"TIMING login {label}: median {median} ms over {len(samples)}")


@pytest.mark.integration
def test_lookalike_emails_collapse_onto_one_account(api):
    client, database = api
    assert client.post(REGISTER, json=register_body(email="kevin@example.com")).status_code == 201
    for lookalike in ("KEVIN@EXAMPLE.COM", " kevin@example.com\t", "\u212aevin@example.com"):
        response = client.post(REGISTER, json=register_body(email=lookalike))
        assert response.status_code == 409, lookalike
    assert users_count(database) == 1


# =============================================================================================
# Input handling
# =============================================================================================


@pytest.mark.integration
def test_a_password_over_the_limit_is_refused_before_any_hashing(api, monkeypatch):
    client, database = api
    calls = []
    for name in ("hash_password", "verify_password", "verify_against_dummy"):
        original = getattr(auth_service, name)

        async def counted(*args, _original=original, _name=name, **kwargs):
            calls.append(_name)
            return await _original(*args, **kwargs)

        monkeypatch.setattr(auth_service, name, counted)
    insert_user(database, email="active@example.com")
    for body, path in (
        (register_body(password="x" * 129), REGISTER),
        (register_body(password="x" * 5000), REGISTER),
        (register_body(password="\U0001f600" * 129), REGISTER),
        ({"email": "active@example.com", "password": "x" * 129}, LOGIN),
        ({"email": "nobody@example.com", "password": "x" * 100_000}, LOGIN),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert calls == []
    assert users_count(database) == 1


@pytest.mark.integration
def test_the_password_limit_counts_characters_and_the_whole_password_is_used(api):
    client, database = api
    for index, password in enumerate(["x" * 128, "\U0001f600" * 128, "ü" * 10]):
        email = f"p{index}@example.com"
        assert (
            client.post(REGISTER, json=register_body(email=email, password=password)).status_code
            == 201
        )
        assert client.post(LOGIN, json={"email": email, "password": password}).status_code == 200
        assert (
            client.post(LOGIN, json={"email": email, "password": password[:-1] + "!"}).status_code
            == 401
        )
    assert client.post(REGISTER, json=register_body(password="x" * 9)).status_code == 400


@pytest.mark.integration
def test_a_null_byte_in_a_password_does_not_truncate_it(api):
    client, _ = api
    secret = "correct\x00horse-battery"
    assert client.post(REGISTER, json=register_body(password=secret)).status_code == 201
    assert (
        client.post(LOGIN, json={"email": "user@example.com", "password": secret}).status_code
        == 200
    )
    for other in ("correct\x00different-tail", "correct", "correct\x00", "correct\x00horse-batter"):
        response = client.post(LOGIN, json={"email": "user@example.com", "password": other})
        assert response.status_code == 401, other


@pytest.mark.integration
@pytest.mark.parametrize(
    "label,content",
    [
        ("empty", b""),
        ("null", b"null"),
        ("list", b"[]"),
        ("number", b"123"),
        ("string", b'"text"'),
        ("true", b"true"),
        ("open brace", b"{"),
        ("trailing comma", b'{"email":"a@example.com",}'),
        ("single quotes", b"{'email':'a@example.com'}"),
        ("not utf-8", b"\xff\xfe\x00{"),
        ("utf-16", '{"email":"a@example.com"}'.encode("utf-16")),
        ("nan", b'{"email":NaN,"fullName":"A","password":"correct horse battery"}'),
        ("infinity", b'{"email":"a@example.com","fullName":"A","password":Infinity}'),
        ("deep nesting", b"[" * 100_000),
        ("deep object nesting", b'{"a":' * 50_000),
        ("huge integer", b'{"email":"a@example.com","password":' + b"9" * 6000 + b"}"),
        ("5 MB of one field", b'{"email":"' + b"a" * 5_000_000 + b'@example.com"}'),
        ("5 MB of whitespace", b" " * 5_000_000 + b"{}"),
        ("control characters", b'{"email":"a@example.com\x01"}'),
        ("wrong types", b'{"email":1,"fullName":[],"password":{}}'),
        ("bool password", b'{"email":"a@example.com","fullName":"A","password":true}'),
    ],
)
@pytest.mark.parametrize("path", [REGISTER, LOGIN])
def test_malformed_bodies_are_a_clean_400_and_create_nothing(api, path, label, content):
    client, database = api
    response = client.post(path, content=content, headers=JSON)
    assert response.status_code == 400, (label, response.status_code, response.text[:200])
    assert response.json()["code"] in {"VALIDATION_ERROR", "HTTP_ERROR"}
    assert set(response.json()) <= {"code", "message", "requestId", "details"}
    assert users_count(database) == 0
    assert (
        sql(database, "SELECT count(*) AS n FROM commerce_identity.refresh_sessions")[0]["n"] == 0
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "content_type",
    [
        None,
        "text/plain",
        "text/html",
        "application/x-www-form-urlencoded",
        "multipart/form-data; boundary=x",
        "application/xml",
        "application/jsonx",
        "text/json",
        "application/octet-stream",
        "json",
    ],
)
def test_a_body_that_is_not_declared_json_is_refused(api, content_type):
    client, database = api
    headers = {"Content-Type": content_type} if content_type else {}
    for path, body in (
        (REGISTER, register_body()),
        (LOGIN, {"email": "a@example.com", "password": "x"}),
    ):
        response = client.post(path, content=json.dumps(body).encode(), headers=headers)
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert users_count(database) == 0


@pytest.mark.integration
def test_a_duplicate_json_key_is_validated_and_used_as_the_same_value(api):
    client, _ = api
    good, bad = "correct horse battery", "short"
    start = '{"email":"d@example.com","fullName":"A","acceptedPolicyVersion":"2026-12-16"'
    refused = f'{start},"password":"{good}","password":"{bad}"}}'
    assert client.post(REGISTER, content=refused, headers=JSON).status_code == 400
    accepted = f'{start},"password":"{bad}","password":"{good}"}}'
    assert client.post(REGISTER, content=accepted, headers=JSON).status_code == 201
    assert client.post(LOGIN, json={"email": "d@example.com", "password": good}).status_code == 200
    assert client.post(LOGIN, json={"email": "d@example.com", "password": bad}).status_code == 401
    twin = (
        '{"email":"x@example.com","email":"y@example.com",'
        '"fullName":"A","password":"correct horse battery","acceptedPolicyVersion":"2026-12-16"}'
    )
    assert client.post(REGISTER, content=twin, headers=JSON).json()["email"] == "y@example.com"


@pytest.mark.integration
@pytest.mark.parametrize(
    "extra",
    [
        {"role": "ADMIN"},
        {"Role": "ADMIN"},
        {"status": "ACTIVE"},
        {"id": "00000000-0000-0000-0000-000000000001"},
        {"passwordHash": "x"},
        {"password_hash": "x"},
        {"isAdmin": True},
        {"createdAt": "2020-01-01T00:00:00Z"},
        {"emailVerified": True},
        {"__proto__": {"role": "ADMIN"}},
        {"constructor": {"prototype": {"role": "ADMIN"}}},
        {"user": {"role": "ADMIN"}},
    ],
    ids=lambda extra: next(iter(extra)),
)
def test_unknown_fields_are_refused_and_never_reach_the_account(api, extra):
    client, database = api
    response = client.post(REGISTER, json=register_body(**extra))
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert users_count(database) == 0
    assert (
        client.post(LOGIN, json={"email": "a@example.com", "password": "x", **extra}).status_code
        == 400
    )
    # A plain registration is always a CUSTOMER, whatever else happens.
    assert client.post(REGISTER, json=register_body()).status_code == 201
    row = sql(database, "SELECT role, status FROM commerce_identity.users")[0]
    assert (row["role"], row["status"]) == ("CUSTOMER", "ACTIVE")


@pytest.mark.integration
def test_email_and_name_limits_hold_at_the_edges(api):
    client, database = api
    edge = "a" * (254 - len("@example.com")) + "@example.com"
    assert len(edge) == 254
    assert client.post(REGISTER, json=register_body(email=edge)).status_code == 201
    assert client.post(LOGIN, json={"email": edge, "password": PASSWORD}).status_code == 200
    for email in (
        "a" + edge,
        "a" * 5000 + "@example.com",
        "no-at-sign",
        "a@b",
        "a@@b.c",
        "a b@c.d",
        "@example.com",
        "a@.com",
        "a@b..c",
        "",
        " ",
    ):
        assert client.post(REGISTER, json=register_body(email=email)).status_code == 400, email
    assert client.post(REGISTER, json=register_body(email="ünï@example.com")).status_code == 201
    assert (
        client.post(
            REGISTER, json=register_body(email="b@example.com", fullName="n" * 150)
        ).status_code
        == 201
    )
    assert (
        client.post(
            REGISTER, json=register_body(email="c@example.com", fullName="n" * 151)
        ).status_code
        == 400
    )
    assert users_count(database) == 3


# --- text the database cannot store is a client error, not a 500 ---------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("email", ["a\u0000b@example.com", "ab@example.com\u0000"])
def test_a_null_byte_in_the_registration_email_is_a_client_error(api, email):
    client, database = api
    assert client.post(REGISTER, json=register_body(email=email)).status_code == 400
    assert users_count(database) == 0


@pytest.mark.integration
def test_a_null_byte_in_the_full_name_is_a_client_error(api):
    client, database = api
    assert client.post(REGISTER, json=register_body(fullName="a\u0000b")).status_code == 400
    assert users_count(database) == 0


@pytest.mark.integration
@pytest.mark.parametrize("email", ["a\\u0000b@example.com", "a\\ud800b@example.com"])
def test_login_with_an_unstorable_email_is_a_client_error(api, email):
    client, _ = api
    body = f'{{"email":"{email}","password":"x"}}'
    assert client.post(LOGIN, content=body, headers=JSON).status_code in {400, 401}


@pytest.mark.integration
def test_the_client_error_for_unstorable_text_leaks_nothing_and_the_service_stays_healthy(
    api, caplog, capfd
):
    caplog.set_level(logging.DEBUG)
    client, database = api
    secret_email = "leak\u0000me@example.com"
    for _ in range(5):
        response = client.post(LOGIN, json={"email": secret_email, "password": "hunter2hunter2"})
        assert_clean_error(response, status=400)
        assert "leak" not in response.text and "hunter2" not in response.text
    out, err = capfd.readouterr()
    for fragment in ("leak", "hunter2"):
        assert fragment not in out + err
    assert client.post(REGISTER, json=register_body()).status_code == 201
    assert (
        client.post(LOGIN, json={"email": "user@example.com", "password": PASSWORD}).status_code
        == 200
    )


@pytest.mark.integration
def test_a_genuine_500_is_a_bare_envelope_and_logs_only_its_type(api, monkeypatch, capfd):
    client, _ = api

    async def explode(*args, **kwargs):
        raise RuntimeError("leak-marker hunter2 postgresql://secret")

    monkeypatch.setattr("commerce_identity.api.login_user", explode)
    response = client.post(LOGIN, json={"email": "a@example.com", "password": "hunter2hunter2"})
    assert response.status_code == 500
    assert set(response.json()) == {"code", "message", "requestId"}
    assert response.json()["code"] == "INTERNAL_ERROR"
    out, err = capfd.readouterr()
    assert "request_failed" in out + err
    for text in (response.text, out + err):
        for fragment in ("leak-marker", "hunter2", "postgresql://", "Traceback", "RuntimeError: "):
            assert fragment not in text


@pytest.mark.integration
def test_a_null_byte_in_the_google_name_is_dropped_and_the_sign_in_succeeds(google):
    response = run_flow(google, name="a\u0000b")
    assert popup_message(response)["status"] == "success"
    names = sql(google.database, "SELECT full_name FROM commerce_identity.users")
    assert [row["full_name"] for row in names] == ["ab"]


# =============================================================================================
# Information leaks
# =============================================================================================

FORBIDDEN_FRAGMENTS = [
    "Traceback",
    'File "',
    "sqlalchemy",
    "asyncpg",
    "psycopg",
    "argon2",
    "$argon2",
    "password_hash",
    "PRIVATE KEY",
    "postgresql://",
    "identity_runtime",
    "identity_owner",
    "commerce_identity",
    "site-packages",
    "uvicorn",
    "starlette",
    "pydantic",
    PASSWORD,
    "leak-marker",
]


def assert_clean_error(response, *, status):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) <= {"code", "message", "requestId", "details"}
    assert re.fullmatch(r"[0-9a-f-]{36}", body["requestId"])
    assert response.headers["x-request-id"] == body["requestId"]
    if "details" in body:
        assert set(body["details"]) == {"fields"}
        assert all(set(field) == {"field", "type"} for field in body["details"]["fields"])
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in response.text, fragment
        assert fragment not in " ".join(response.headers.values()), fragment


@pytest.mark.integration
def test_error_responses_are_a_bare_envelope(api):
    client, database = api
    insert_user(database, email="active@example.com")
    marker = "leak-marker@example.com"
    cases = [
        (client.post(REGISTER, json=register_body(email=marker, password="short")), 400),
        (client.post(REGISTER, json=register_body(email=marker, role="ADMIN")), 400),
        (client.post(REGISTER, content=b"{leak-marker", headers=JSON), 400),
        (client.post(REGISTER, json=register_body(email="active@example.com")), 409),
        (client.post(LOGIN, json={"email": marker, "password": PASSWORD}), 401),
        (client.post(LOGIN, json={"email": "active@example.com", "password": "leak-marker"}), 401),
        (client.post(LOGIN, json={"email": marker}), 400),
        (client.get(ME), 401),
        (client.get(ME, headers={"Authorization": "Bearer leak-marker"}), 401),
        (client.post(REFRESH, headers={"Origin": ORIGIN}), 401),
        (
            client.post(REFRESH, headers={"Origin": ORIGIN, "Cookie": "refreshToken=leak-marker"}),
            401,
        ),
        (client.post(REFRESH, headers={"Origin": "http://leak-marker.example"}), 403),
        (client.get("/api/v1/auth/leak-marker"), 404),
        (client.get(LOGIN), 405),
        (client.delete(REGISTER), 405),
    ]
    for response, status in cases:
        assert_clean_error(response, status=status)
        assert "leak-marker" not in response.text


@pytest.mark.integration
def test_unavailable_dependencies_are_reported_without_detail(identity_database):
    without_database = Settings(
        _env_file=None, jwt_private_key_pem=SecretStr(PEM), auth_trusted_origins=ORIGIN
    )
    without_key = make_settings(
        identity_database, jwt_private_key_pem=None, auth_trusted_origins=ORIGIN
    )
    with TestClient(create_app(without_database, clock=lambda: NOW)) as client:
        response = client.post(REGISTER, json=register_body())
        assert_clean_error(response, status=503)
        assert response.json()["code"] == "DATABASE_UNAVAILABLE"
    with TestClient(create_app(without_key, clock=lambda: NOW)) as client:
        for response in (
            client.post(LOGIN, json={"email": "a@example.com", "password": "x"}),
            client.get(ME, headers={"Authorization": "Bearer x"}),
            client.post(REFRESH, headers={"Origin": ORIGIN}),
        ):
            assert_clean_error(response, status=503)
            assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"


def test_secrets_are_masked_in_every_rendering_of_the_settings():
    settings = Settings(
        _env_file=None,
        jwt_private_key_pem=SecretStr(PEM),
        oauth_cookie_secret=SecretStr(COOKIE_SECRET),
        google_client_secret=SecretStr(CLIENT_SECRET),
        google_client_id="id",
        google_redirect_uri="http://localhost:3100/cb",
    )
    renderings = [
        repr(settings),
        str(settings),
        settings.model_dump_json(),
        json.dumps(settings.model_dump(), default=str),
    ]
    for text in renderings:
        for secret in (CLIENT_SECRET, COOKIE_SECRET, "BEGIN PRIVATE KEY", PEM.splitlines()[1]):
            assert secret not in text


def test_the_published_api_description_contains_no_secret():
    settings = Settings(
        _env_file=None,
        jwt_private_key_pem=SecretStr(PEM),
        oauth_cookie_secret=SecretStr(COOKIE_SECRET),
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        description = client.get("/openapi.json").text
    for secret in (PEM.splitlines()[1], COOKIE_SECRET, CLIENT_SECRET, "postgresql://"):
        assert secret not in description


# --- nothing secret is written to the logs --------------------------------------------------------


@pytest.mark.integration
def test_no_secret_reaches_the_logs_in_any_flow(google, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    client, database, fake = google.client, google.database, google.fake
    password = "S3cret-Pa55-\u03a9\u03a9-marker"
    wrong = "Wr0ng-Pa55-\u03a9\u03a9-marker"
    seen: dict[str, str] = {
        "password": password,
        "wrong password": wrong,
        "client secret": CLIENT_SECRET,
        "cookie secret": COOKIE_SECRET,
    }
    headers = {"Origin": ORIGIN}

    assert (
        client.post(
            REGISTER, json=register_body(email="log@example.com", password=password)
        ).status_code
        == 201
    )
    assert (
        client.post(LOGIN, json={"email": "log@example.com", "password": wrong}).status_code == 401
    )
    logged_in = client.post(LOGIN, json={"email": "log@example.com", "password": password})
    seen["access token"] = logged_in.json()["accessToken"]
    seen["refresh token"] = client.cookies.get("refreshToken")
    rotated = client.post(REFRESH, headers=headers)
    assert rotated.status_code == 200
    seen["rotated access token"] = rotated.json()["accessToken"]
    seen["rotated refresh token"] = client.cookies.get("refreshToken")
    assert (
        client.get(ME, headers={"Authorization": f"Bearer {seen['access token']}"}).status_code
        == 200
    )
    stale = client.post(
        REFRESH, headers={**headers, "Cookie": f"refreshToken={seen['refresh token']}"}
    )
    assert stale.status_code == 401
    seen["password hash"] = sql(database, "SELECT password_hash FROM commerce_identity.users")[0][
        "password_hash"
    ]

    # Google: sign in, then link, with the secrets each step handles collected on the way.
    response, params = begin(google)
    oauth_cookie = next(
        h for h in response.headers.get_list("set-cookie") if h.startswith("googleOAuth=")
    )
    seen["oauth cookie"] = oauth_cookie.split(";")[0].partition("=")[2]
    seen["state"], seen["nonce"] = params["state"], params["nonce"]
    code = fake.issue(params, sub="log-sub", email="google-log@example.com")
    seen["google code"], seen["google id token"] = code, fake.codes[code][1]
    seen["verifier"] = google.app.state.auth.cookie_cipher.unseal(
        "googleOAuth", seen["oauth cookie"]
    )["verifier"]
    done = callback(google, code=code, state=params["state"])
    assert popup_message(done)["status"] == "success"
    ticket_response = link_begin(google, seen["access token"], password=password)
    assert ticket_response.status_code == 204
    seen["link ticket"] = ticket_response.headers["set-cookie"].split(";")[0].partition("=")[2]
    failed = run_flow(google, state="x" * 43)
    assert error_code(failed) == "GOOGLE_AUTH_FAILED"
    fake.token_mode = "network"
    run_flow(google)
    fake.token_mode = "ok"
    # A request that ends in a 500 is logged too.

    out, err = capfd.readouterr()
    # The test client logs its own requests (with their URLs) through ``httpx``; those lines are
    # not the service's output.
    service_records = [r for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))]
    everything = "\n".join(
        [out, err, *[r.getMessage() for r in service_records]]
        + [str(r.args) for r in service_records]
        + [r.exc_text or "" for r in service_records]
    )
    assert everything.count("request_completed") >= 10, (
        "the test must see the service's own log lines"
    )
    for label, secret in seen.items():
        assert secret, label
        assert secret not in everything, f"{label} was logged"
    assert "BEGIN PRIVATE KEY" not in everything
    assert PEM.splitlines()[1] not in everything
    assert "log@example.com" not in everything, "email addresses must not be logged"
    assert "google-log@example.com" not in everything


@pytest.mark.integration
def test_create_admin_prints_and_logs_neither_the_password_nor_its_hash(
    identity_database, caplog, capfd
):
    caplog.set_level(logging.DEBUG)
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(identity_database)
    secret = "Adm1n-S3cret-\u03a9-marker"
    code, out, err = invoke(settings, email="root@example.com", password=secret)
    assert code == 0, err
    again, out2, err2 = invoke(settings, email="root@example.com", password=secret)
    assert again == 1
    mismatch, out3, err3 = invoke(
        settings, email="other@example.com", password=secret, confirm="different-one-1"
    )
    assert mismatch == 1
    stored = sql(identity_database, "SELECT password_hash FROM commerce_identity.users")[0][
        "password_hash"
    ]
    assert PasswordHasher().verify(stored, secret)
    captured_out, captured_err = capfd.readouterr()
    everything = "\n".join(
        [out, err, out2, err2, out3, err3, captured_out, captured_err, caplog.text]
    )
    for text in (secret, stored, "different-one-1", "$argon2"):
        assert text not in everything
    assert "Created ADMIN" in out


# =============================================================================================
# The refresh cookie on every branch
# =============================================================================================


@pytest.fixture(params=[False, True], ids=["plain", "secure"])
def cookie_api(request, identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(
        identity_database, auth_trusted_origins=ORIGIN, refresh_cookie_secure=request.param
    )
    with TestClient(
        create_app(settings, clock=lambda: NOW), raise_server_exceptions=False
    ) as client:
        yield client, identity_database, request.param


def set_cookies(response) -> list[list[str]]:
    return [
        [part.strip() for part in header.split(";")]
        for header in response.headers.get_list("set-cookie")
    ]


def assert_refresh_cookie(response, *, secure, deleted=False):
    # A sign-in also sets the device cookie of the rate limit (IDN-24); it keeps its own path
    # and the same Secure setting, and nothing else rides along.
    all_cookies = set_cookies(response)
    devices = [c for c in all_cookies if c[0].startswith("loginDevice=")]
    cookies = [c for c in all_cookies if c not in devices]
    assert len(devices) <= 1, all_cookies
    for device in devices:
        lowered_device = [a.lower() for a in device[1:]]
        assert "path=/api/v1/auth/login" in lowered_device and "httponly" in lowered_device
        assert ("secure" in lowered_device) is secure
    assert len(cookies) == 1, cookies
    first, *attributes = cookies[0]
    name, _, value = first.partition("=")
    lowered = [a.lower() for a in attributes]
    assert name == "refreshToken"
    if deleted:
        assert value in {"", '""'}
        assert "max-age=0" in lowered
    else:
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", value)
        assert f"max-age={SEVEN_DAYS}" in lowered
    assert "path=/api/v1/auth" in lowered
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert ("secure" in lowered) is secure
    assert not [a for a in lowered if a.startswith("domain")]
    allowed = {
        "path=/api/v1/auth",
        "httponly",
        "samesite=lax",
        "secure",
        "max-age=0",
        f"max-age={SEVEN_DAYS}",
    }
    assert [a for a in lowered if a not in allowed and not a.startswith("expires=")] == []
    return value


@pytest.mark.integration
def test_the_refresh_cookie_has_the_same_attributes_wherever_it_is_set_or_cleared(cookie_api):
    client, database, secure = cookie_api
    insert_user(database)
    client.cookies.clear()
    login = client.post(LOGIN, json={"email": "user@example.com", "password": PASSWORD})
    first = assert_refresh_cookie(login, secure=secure)
    assert login.headers["cache-control"] == "no-store"

    rotated = client.post(REFRESH, headers={"Origin": ORIGIN, "Cookie": f"refreshToken={first}"})
    assert rotated.status_code == 200
    second = assert_refresh_cookie(rotated, secure=secure)
    assert second != first
    assert rotated.headers["cache-control"] == "no-store"

    for cookie in (f"refreshToken={second}", "refreshToken=garbage", None):
        headers = {"Origin": ORIGIN, **({"Cookie": cookie} if cookie else {})}
        client.cookies.clear()
        out = client.post(LOGOUT, headers=headers)
        assert out.status_code == 204
        assert_refresh_cookie(out, secure=secure, deleted=True)
        assert out.headers["cache-control"] == "no-store"

    # Every refusal leaves the browser's cookie exactly as it was.
    client.cookies.clear()
    refusals = [
        client.post(LOGIN, json={"email": "user@example.com", "password": "wrong password"}),
        client.post(LOGIN, json={"email": "nobody@example.com", "password": "x"}),
        client.post(LOGIN, json={"email": "user@example.com"}),
        client.post(REGISTER, json=register_body()),
        client.post(REGISTER, json=register_body(email="user@example.com")),
        client.post(REFRESH, headers={"Origin": ORIGIN, "Cookie": f"refreshToken={first}"}),
        client.post(REFRESH, headers={"Origin": ORIGIN}),
        client.post(
            REFRESH, headers={"Origin": "http://evil.example", "Cookie": f"refreshToken={second}"}
        ),
        client.post(
            LOGOUT, headers={"Origin": "http://evil.example", "Cookie": f"refreshToken={second}"}
        ),
        client.get(ME),
    ]
    for response in refusals[:3] + refusals[5:]:
        assert response.status_code in {400, 401, 403}
    for response in refusals:
        assert "refreshtoken" not in response.headers.get("set-cookie", "").lower(), (
            response.request.url
        )


@pytest.mark.integration
def test_a_disabled_login_and_a_new_registration_set_no_cookie(cookie_api):
    client, database, _ = cookie_api
    insert_user(database, email="d@example.com", status="DISABLED")
    disabled = client.post(LOGIN, json={"email": "d@example.com", "password": PASSWORD})
    assert disabled.status_code == 403
    registered = client.post(REGISTER, json=register_body(email="new@example.com"))
    assert registered.status_code == 201
    for response in (disabled, registered):
        assert "set-cookie" not in response.headers
    assert registered.headers["cache-control"] == "no-store"


FORGOT = "/api/v1/auth/password/forgot"
RESEND_VERIFICATION = "/api/v1/users/me/email-verification"
MALFORMED_EMAIL_VARIANTS = [
    "x,victim@mailbox.io",
    "<victim@example.com>",
    "x<v@e.com>",
    "a(b)@example.com",
    "a;b@example.com",
    '"a"@example.com',
    "a@b@c.com",
    "a:b@example.com",
]


@pytest.mark.integration
@pytest.mark.parametrize("bad_email", MALFORMED_EMAIL_VARIANTS)
def test_auth_endpoints_reject_multi_recipient_and_separator_emails(api, bad_email):
    client, database = api
    requests = [
        client.post(REGISTER, json=register_body(email=bad_email)),
        client.post(LOGIN, json={"email": bad_email, "password": PASSWORD}),
        client.post(FORGOT, json={"email": bad_email}),
    ]
    for response in requests:
        assert response.status_code == 400, (bad_email, response.text)
        body = response.json()
        assert body["code"] == "VALIDATION_ERROR"
        assert [f["field"] for f in body["details"]["fields"]] == ["body.email"]
        assert "HeaderParseError" not in response.text
        assert "HeaderDefect" not in response.text
        assert "addr_spec" not in response.text
    assert users_count(database) == 0


@pytest.mark.integration
@pytest.mark.parametrize(
    "valid_email",
    [
        "user+tag@example.com",
        "first.last@sub.domain.co",
        "u_1-2@example.io",
    ],
)
def test_auth_endpoints_accept_valid_email_formats(api, valid_email):
    client, _ = api
    registered = client.post(REGISTER, json=register_body(email=valid_email))
    assert registered.status_code == 201, registered.text
    assert registered.json()["email"] == valid_email

    logged_in = client.post(LOGIN, json={"email": valid_email, "password": PASSWORD})
    assert logged_in.status_code == 200, logged_in.text
    access_token = logged_in.json()["accessToken"]

    forgot = client.post(FORGOT, json={"email": valid_email})
    assert forgot.status_code == 202, forgot.text

    resend = client.post(
        RESEND_VERIFICATION,
        headers={"Authorization": f"Bearer {access_token}"},
        json={"locale": "en"},
    )
    assert resend.status_code == 202, resend.text
