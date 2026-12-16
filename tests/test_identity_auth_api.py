"""Registration and login against a disposable PostgreSQL (``--run-postgres``)."""

import asyncio
import hashlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest
from argon2 import PasswordHasher, Type
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from commerce_identity import auth_service
from commerce_identity.access_tokens import AccessTokenService, load_private_key
from commerce_identity.main import create_app
from commerce_identity.passwords import needs_rehash
from commerce_identity.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
ISSUER = "commerce-identity-service"
PASSWORD = "correct horse battery"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = PRIVATE_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
# Fixed for the whole run but close to real time: PyJWT checks token expiry against the real clock.
NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture(scope="module")
def identity_database(postgres_test):
    password = quote(postgres_test["password"], safe="")
    port = postgres_test["port"]
    runtime_url = f"postgresql://identity_runtime:{password}@127.0.0.1:{port}/commerce_test"
    env = {
        **postgres_test["env"],
        "DB_SSL_MODE": "disable",
        "SERVICE_NAME": "identity-service",
        "DB_SCHEMA": "commerce_identity",
        "DATABASE_URL": runtime_url,
        "MIGRATION_DATABASE_URL": (
            f"postgresql://identity_migrator:{password}@127.0.0.1:{port}/commerce_test"
        ),
    }
    for arguments in [
        ["bootstrap", "--target", "test", "--apply"],
        ["upgrade", "--service", "identity-service", "--apply"],
        ["check", "--service", "identity-service"],
    ]:
        result = subprocess.run(
            [sys.executable, "scripts/database.py", *arguments],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout
    return {**postgres_test, "runtime_url": runtime_url}


def sql(database, statement, parameters=None):
    async def run():
        engine = create_async_engine(database["admin_url"], poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), parameters or {})
                return result.mappings().all() if result.returns_rows else None
        finally:
            await engine.dispose()

    return asyncio.run(run())


def make_settings(database, **overrides):
    values = {
        "_env_file": None,
        "database_enabled": True,
        "database_url": database["runtime_url"],
        "db_ssl_mode": "disable",
        "jwt_private_key_pem": SecretStr(PEM),
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def identity(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    with TestClient(create_app(make_settings(identity_database), clock=lambda: NOW)) as client:
        yield client, identity_database


def register_body(**overrides):
    body = {
        "email": "user@example.com",
        "fullName": "Nguyễn An",
        "password": PASSWORD,
        "acceptedPolicyVersion": "2026-12-16",
    }
    body.update(overrides)
    return body


def insert_user(database, *, email="user@example.com", password=PASSWORD, status="ACTIVE", **kw):
    user_id = kw.get("user_id", uuid4())
    password_hash = kw.get("password_hash", PasswordHasher().hash(password) if password else None)
    sql(
        database,
        "INSERT INTO commerce_identity.users (id, email, password_hash, full_name, role, status)"
        " VALUES (:id, :email, :hash, 'Test User', 'CUSTOMER', :status)",
        {"id": user_id, "email": email, "hash": password_hash, "status": status},
    )
    return user_id


def count(database, table):
    return sql(database, f"SELECT count(*) AS n FROM commerce_identity.{table}")[0]["n"]


# --- register ---------------------------------------------------------------------------


@pytest.mark.integration
def test_register_creates_active_customer_with_hashed_password(identity):
    client, database = identity
    response = client.post("/api/v1/auth/register", json=register_body())
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "email",
        "fullName",
        "role",
        "status",
        "emailVerified",
        "privacyPolicyVersion",
    }
    assert body["privacyPolicyVersion"] == "2026-12-16"
    assert body["emailVerified"] is False
    assert (body["email"], body["fullName"]) == ("user@example.com", "Nguyễn An")
    assert (body["role"], body["status"]) == ("CUSTOMER", "ACTIVE")
    assert response.headers["cache-control"] == "no-store"
    row = sql(database, "SELECT * FROM commerce_identity.users")[0]
    assert str(row["id"]) == body["id"]
    assert row["password_hash"].startswith("$argon2id$")
    assert PASSWORD not in row["password_hash"]
    assert PASSWORD not in response.text


@pytest.mark.integration
def test_register_normalizes_email_and_trims_name(identity):
    client, database = identity
    response = client.post(
        "/api/v1/auth/register",
        json=register_body(email="  USER@Example.COM ", fullName="  An  "),
    )
    assert response.status_code == 201
    assert response.json()["email"] == "user@example.com"
    assert response.json()["fullName"] == "An"
    assert sql(database, "SELECT email FROM commerce_identity.users")[0]["email"] == (
        "user@example.com"
    )


@pytest.mark.integration
def test_register_duplicate_email_ignores_case_and_creates_nothing(identity):
    client, database = identity
    assert client.post("/api/v1/auth/register", json=register_body()).status_code == 201
    response = client.post(
        "/api/v1/auth/register", json=register_body(email="USER@example.com", fullName="Other")
    )
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"
    assert set(response.json()) == {"code", "message", "requestId"}
    assert count(database, "users") == 1


@pytest.mark.integration
def test_register_simultaneous_duplicates_create_one_user(identity):
    client, database = identity
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda _: client.post("/api/v1/auth/register", json=register_body()).status_code,
                range(4),
            )
        )
    assert sorted(results) == [201, 409, 409, 409]
    assert count(database, "users") == 1


@pytest.mark.integration
@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "a" * 9},
        {"password": "a" * 129},
        {"password": 1234567890},
        {"password": None},
        {"fullName": ""},
        {"fullName": "   "},
        {"fullName": "a" * 151},
        {"fullName": 123},
        {"email": "plain"},
        {"email": "a@b"},
        {"email": "a b@example.com"},
        {"email": ""},
        {"email": "a" * 250 + "@example.com"},
        {"role": "ADMIN"},
        {"status": "ACTIVE"},
        {"id": str(uuid4())},
    ],
)
def test_register_rejects_invalid_input_and_creates_nothing(identity, overrides):
    client, database = identity
    response = client.post("/api/v1/auth/register", json=register_body(**overrides))
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert count(database, "users") == 0


@pytest.mark.integration
def test_register_accepts_boundary_lengths_by_code_point(identity):
    client, _ = identity
    ten_with_emoji = "a" * 9 + "😀"
    assert len(ten_with_emoji.encode()) > 10
    response = client.post(
        "/api/v1/auth/register", json=register_body(password=ten_with_emoji, fullName="n" * 150)
    )
    assert response.status_code == 201


@pytest.mark.integration
def test_register_errors_never_echo_the_password(identity):
    client, _ = identity
    secret = "sh0rt-pw"
    response = client.post("/api/v1/auth/register", json=register_body(password=secret))
    assert response.status_code == 400
    assert secret not in response.text


@pytest.mark.integration
def test_register_does_not_log_in_or_set_cookies(identity):
    client, database = identity
    response = client.post("/api/v1/auth/register", json=register_body())
    assert "set-cookie" not in response.headers
    assert "accessToken" not in response.text
    assert count(database, "refresh_sessions") == 0


# --- login ------------------------------------------------------------------------------


def login(client, **overrides):
    body = {"email": "user@example.com", "password": PASSWORD}
    body.update(overrides)
    return client.post("/api/v1/auth/login", json=body)


@pytest.mark.integration
def test_login_returns_token_user_and_refresh_cookie(identity):
    client, database = identity
    user_id = insert_user(database)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": PASSWORD},
        headers={"User-Agent": "UnitTestBrowser/1.0"},
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"accessToken", "expiresIn", "user"}
    assert body["expiresIn"] == 900
    assert body["user"] == {
        "id": str(user_id),
        "email": "user@example.com",
        "fullName": "Test User",
        "role": "CUSTOMER",
        "status": "ACTIVE",
        "emailVerified": False,
        "privacyPolicyVersion": None,
    }
    assert response.headers["cache-control"] == "no-store"

    claims = AccessTokenService(
        private_key=load_private_key(PEM), issuer=ISSUER, clock=lambda: NOW
    ).verify(body["accessToken"])
    assert claims.user_id == user_id

    cookie = client.cookies.get("refreshToken", path="/api/v1/auth")
    assert cookie is not None
    header = response.headers["set-cookie"]
    parts = [part.strip().lower() for part in header.split(";")]
    assert "httponly" in parts
    assert "samesite=lax" in parts
    assert "path=/api/v1/auth" in parts
    assert "secure" not in parts
    assert f"max-age={7 * 24 * 3600}" in parts

    session = sql(database, "SELECT * FROM commerce_identity.refresh_sessions")[0]
    assert session["token_hash"] == hashlib.sha256(cookie.encode()).hexdigest()
    assert session["user_id"] == user_id
    assert session["revoked_at"] is None and session["replaced_by_id"] is None
    assert session["expires_at"] == NOW + timedelta(days=7)
    assert session["family_expires_at"] == NOW + timedelta(days=30)
    assert session["user_agent"] == "UnitTestBrowser/1.0"
    # The raw refresh token and the access token are never stored.
    stored = str(
        sql(database, "SELECT row_to_json(r)::text AS j FROM commerce_identity.refresh_sessions r")
    )
    assert cookie not in stored and body["accessToken"] not in stored


@pytest.mark.integration
def test_login_cookie_is_secure_when_configured(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    insert_user(identity_database)
    settings = make_settings(identity_database, refresh_cookie_secure=True)
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        response = login(client)
    assert "secure" in [p.strip().lower() for p in response.headers["set-cookie"].split(";")]


@pytest.mark.integration
def test_login_email_is_case_and_space_insensitive(identity):
    client, database = identity
    insert_user(database)
    assert login(client, email="  USER@Example.com ").status_code == 200


@pytest.mark.integration
def test_registered_user_can_log_in(identity):
    client, _ = identity
    assert client.post("/api/v1/auth/register", json=register_body()).status_code == 201
    assert login(client).status_code == 200


@pytest.mark.integration
def test_each_login_starts_a_new_family(identity):
    client, database = identity
    insert_user(database)
    assert login(client).status_code == 200
    assert login(client).status_code == 200
    rows = sql(database, "SELECT family_id, revoked_at FROM commerce_identity.refresh_sessions")
    assert len(rows) == 2
    assert len({row["family_id"] for row in rows}) == 2
    assert all(row["revoked_at"] is None for row in rows)


def failure_shape(response):
    body = response.json()
    return response.status_code, body["code"], body["message"], frozenset(body)


@pytest.mark.integration
def test_login_failures_are_indistinguishable_and_store_nothing(identity):
    client, database = identity
    insert_user(database)
    insert_user(database, email="google@example.com", password=None)
    wrong_password = login(client, password="not the password")
    unknown_email = login(client, email="nobody@example.com")
    passwordless = login(client, email="google@example.com")
    shapes = {failure_shape(r) for r in (wrong_password, unknown_email, passwordless)}
    expected = (401, "AUTH_INVALID", "Invalid email or password")
    assert shapes == {(*expected, frozenset({"code", "message", "requestId"}))}
    for response in (wrong_password, unknown_email, passwordless):
        assert "set-cookie" not in response.headers
    assert count(database, "refresh_sessions") == 0


@pytest.mark.integration
def test_unknown_email_and_passwordless_user_still_pay_the_hashing_cost(identity, monkeypatch):
    client, database = identity
    insert_user(database)
    insert_user(database, email="google@example.com", password=None)
    calls = []
    real = auth_service.verify_against_dummy

    async def spy(password):
        calls.append(password)
        return await real(password)

    monkeypatch.setattr(auth_service, "verify_against_dummy", spy)
    login(client, email="nobody@example.com", password="probe-1")
    login(client, email="google@example.com", password="probe-2")
    login(client, password="probe-3")
    login(client)
    assert calls == ["probe-1", "probe-2"]


@pytest.mark.integration
def test_disabled_user_is_refused_only_after_the_password_is_proven(identity):
    client, database = identity
    insert_user(database, status="DISABLED")
    wrong = login(client, password="not the password")
    assert failure_shape(wrong)[:2] == (401, "AUTH_INVALID")
    right = login(client)
    assert right.status_code == 403
    assert right.json()["code"] == "FORBIDDEN"
    assert "set-cookie" not in right.headers
    assert "accessToken" not in right.text
    assert count(database, "refresh_sessions") == 0


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    [
        {"email": "user@example.com"},
        {"password": PASSWORD},
        {"email": "user@example.com", "password": ""},
        {"email": "user@example.com", "password": "a" * 129},
        {"email": "user@example.com", "password": 123},
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "user@example.com", "password": PASSWORD, "role": "ADMIN"},
    ],
)
def test_login_rejects_malformed_bodies(identity, body):
    client, database = identity
    insert_user(database)
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert count(database, "refresh_sessions") == 0


@pytest.mark.integration
def test_login_accepts_short_passwords_for_existing_accounts(identity):
    client, database = identity
    insert_user(database, password="short")
    assert login(client, password="short").status_code == 200


@pytest.mark.integration
def test_login_upgrades_an_outdated_hash_only_after_success(identity):
    client, database = identity
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1, type=Type.ID).hash(PASSWORD)
    assert needs_rehash(weak)
    user_id = insert_user(database, password_hash=weak)
    assert login(client, password="not the password").status_code == 401
    assert (
        sql(database, "SELECT password_hash FROM commerce_identity.users")[0]["password_hash"]
        == weak
    )
    assert login(client).status_code == 200
    stored = sql(
        database, "SELECT password_hash FROM commerce_identity.users WHERE id = :i", {"i": user_id}
    )
    assert stored[0]["password_hash"] != weak
    assert not needs_rehash(stored[0]["password_hash"])
    assert login(client).status_code == 200


@pytest.mark.integration
def test_rehash_never_overwrites_a_password_changed_in_the_meantime(identity, monkeypatch):
    client, database = identity
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1, type=Type.ID).hash(PASSWORD)
    insert_user(database, password_hash=weak)
    newer = PasswordHasher().hash("a newer password")
    real_hash = auth_service.hash_password

    async def hash_after_concurrent_change(password):
        await asyncio.to_thread(
            sql, database, "UPDATE commerce_identity.users SET password_hash = :h", {"h": newer}
        )
        return await real_hash(password)

    monkeypatch.setattr(auth_service, "hash_password", hash_after_concurrent_change)
    assert login(client).status_code == 200
    stored = sql(database, "SELECT password_hash FROM commerce_identity.users")[0]
    assert stored["password_hash"] == newer


@pytest.mark.integration
def test_login_without_a_signing_key_is_unavailable_and_stores_nothing(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    insert_user(identity_database)
    settings = make_settings(identity_database, jwt_private_key_pem=None)
    with TestClient(create_app(settings)) as client:
        response = login(client)
        register = client.post("/api/v1/auth/register", json=register_body(email="b@example.com"))
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "set-cookie" not in response.headers
    assert count(identity_database, "refresh_sessions") == 0
    assert register.status_code == 201


@pytest.mark.integration
def test_simultaneous_logins_do_not_hold_a_database_connection_while_hashing(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    insert_user(identity_database)
    settings = make_settings(
        identity_database, db_pool_size=1, db_max_overflow=0, db_pool_timeout_seconds=1
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(lambda _: login(client).status_code, range(8)))
    assert statuses == [200] * 8
    assert count(identity_database, "refresh_sessions") == 8


@pytest.mark.integration
def test_user_agent_is_truncated_and_optional(identity):
    client, database = identity
    insert_user(database)
    client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": PASSWORD},
        headers={"User-Agent": "x" * 2000},
    )
    stored = sql(database, "SELECT user_agent FROM commerce_identity.refresh_sessions")[0]
    assert stored["user_agent"] == "x" * auth_service.MAX_USER_AGENT_LENGTH
    sql(database, "TRUNCATE commerce_identity.refresh_sessions")
    client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": PASSWORD},
        headers={"User-Agent": ""},
    )
    assert (
        sql(database, "SELECT user_agent FROM commerce_identity.refresh_sessions")[0]["user_agent"]
        is None
    )


@pytest.mark.integration
def test_responses_carry_a_request_id(identity):
    client, database = identity
    insert_user(database)
    request_id = str(uuid4())
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "wrong password"},
        headers={"X-Request-Id": request_id},
    )
    assert response.json()["requestId"] == request_id
    assert UUID(response.headers["x-request-id"]) == UUID(request_id)
