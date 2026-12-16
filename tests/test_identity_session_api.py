"""Refresh, logout and GET /users/me against a disposable PostgreSQL (``--run-postgres``)."""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from test_identity_auth_api import (  # noqa: F401
    ISSUER,
    NOW,
    PASSWORD,
    PEM,
    count,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity import auth_service
from commerce_identity.access_tokens import AccessTokenService, load_private_key
from commerce_identity.main import create_app
from commerce_identity.refresh_tokens import new_refresh_token

ORIGIN = "http://localhost:3100"
EMAIL = "user@example.com"
SESSION_TABLE = "commerce_identity.refresh_sessions"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def app(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock = Clock()
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    with TestClient(create_app(settings, clock=clock)) as client:
        yield client, identity_database, clock


def cookie_header(token):
    return {"Cookie": f"refreshToken={token}"} if token is not None else {}


def call(client, method, path, *, token=None, origin=ORIGIN, headers=None):
    """Send a request with exactly the given cookie and origin, ignoring the cookie jar."""
    client.cookies.clear()
    sent = {**cookie_header(token), **(headers or {})}
    if origin is not None:
        sent["Origin"] = origin
    return client.request(method, path, headers=sent)


def refresh(client, token, **kwargs):
    return call(client, "POST", "/api/v1/auth/refresh", token=token, **kwargs)


def logout(client, token, **kwargs):
    return call(client, "POST", "/api/v1/auth/logout", token=token, **kwargs)


def me(client, bearer):
    headers = {"Authorization": bearer} if bearer is not None else {}
    return call(client, "GET", "/api/v1/users/me", origin=None, headers=headers)


def sign_in(client, database, **user):
    """Insert a user, log in, and return (user_id, access_token, refresh_token)."""
    user_id = insert_user(database, **user)
    client.cookies.clear()
    response = client.post(
        "/api/v1/auth/login", json={"email": user.get("email", EMAIL), "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return user_id, response.json()["accessToken"], client.cookies.get("refreshToken")


def rows(database, where="TRUE"):
    return sql(database, f"SELECT * FROM {SESSION_TABLE} WHERE {where} ORDER BY created_at, id")


def token_row(database, token):
    digest = hashlib.sha256(token.encode()).hexdigest()
    return sql(database, f"SELECT * FROM {SESSION_TABLE} WHERE token_hash = :h", {"h": digest})[0]


def insert_session(database, user_id, *, family_id=None, idle_days=7, family_days=30, **extra):
    """Insert a refresh session row directly and return its raw token."""
    issued = new_refresh_token()
    sql(
        database,
        f"INSERT INTO {SESSION_TABLE} (id, user_id, family_id, token_hash, expires_at,"
        " family_expires_at, revoked_at) VALUES (:id, :user, :family, :hash, :idle, :fam, :rev)",
        {
            "id": uuid4(),
            "user": user_id,
            "family": family_id or uuid4(),
            "hash": issued.token_hash,
            "idle": NOW + timedelta(days=idle_days),
            "fam": NOW + timedelta(days=family_days),
            "rev": extra.get("revoked_at"),
        },
    )
    return issued.token


def cookie_attributes(response):
    return [part.strip().lower() for part in response.headers["set-cookie"].split(";")]


# --- refresh: success -----------------------------------------------------------------------


@pytest.mark.integration
def test_refresh_rotates_the_token_and_returns_a_new_access_token(app):
    client, database, clock = app
    user_id, first_access, first_token = sign_in(client, database)
    clock.now = NOW + timedelta(hours=1)

    response = refresh(client, first_token, headers={"User-Agent": "RefreshBrowser/2.0"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"accessToken", "expiresIn", "user"}
    assert body["expiresIn"] == 900
    assert body["user"]["id"] == str(user_id)
    assert response.headers["cache-control"] == "no-store"
    # The Access Token is a fresh one for the same user (it carries the new clock time).
    payload = jwt.decode(body["accessToken"], options={"verify_signature": False})
    assert payload["sub"] == str(user_id)
    assert payload["iat"] == int((NOW + timedelta(hours=1)).timestamp())
    assert body["accessToken"] != first_access

    new_token = client.cookies.get("refreshToken", path="/api/v1/auth")
    assert new_token is not None and new_token != first_token
    attributes = cookie_attributes(response)
    assert f"refreshtoken={new_token}".lower() in attributes
    assert {"httponly", "samesite=lax", "path=/api/v1/auth"} <= set(attributes)
    assert "secure" not in attributes
    assert f"max-age={7 * 24 * 3600}" in attributes

    old, new = token_row(database, first_token), token_row(database, new_token)
    assert old["revoked_at"] == NOW + timedelta(hours=1)
    assert old["replaced_by_id"] == new["id"]
    assert new["revoked_at"] is None and new["replaced_by_id"] is None
    assert new["family_id"] == old["family_id"]
    assert new["user_id"] == user_id
    assert new["family_expires_at"] == old["family_expires_at"] == NOW + timedelta(days=30)
    assert new["expires_at"] == NOW + timedelta(hours=1, days=7)
    assert new["user_agent"] == "RefreshBrowser/2.0"
    assert len(rows(database)) == 2
    stored = str(sql(database, f"SELECT row_to_json(r)::text AS j FROM {SESSION_TABLE} r"))
    assert new_token not in stored and body["accessToken"] not in stored


@pytest.mark.integration
def test_refresh_cookie_is_secure_when_configured(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(
        identity_database, auth_trusted_origins=ORIGIN, refresh_cookie_secure=True
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        _, _, token = sign_in(client, identity_database)
        response = refresh(client, token)
    assert response.status_code == 200
    assert "secure" in cookie_attributes(response)


@pytest.mark.integration
def test_a_chain_of_refreshes_keeps_one_family_with_one_live_token(app):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    for _ in range(3):
        response = refresh(client, token)
        assert response.status_code == 200
        token = client.cookies.get("refreshToken", path="/api/v1/auth")
    all_rows = rows(database)
    assert len(all_rows) == 4
    assert len({row["family_id"] for row in all_rows}) == 1
    assert [row["revoked_at"] is None for row in all_rows] == [False, False, False, True]
    assert [row["replaced_by_id"] is None for row in all_rows] == [False, False, False, True]


@pytest.mark.integration
def test_the_idle_expiry_slides_but_never_passes_the_family_expiry(app):
    client, database, clock = app
    _, _, token = sign_in(client, database)
    family_end = NOW + timedelta(days=30)
    for day in (6, 12, 18, 24):
        clock.now = NOW + timedelta(days=day)
        response = refresh(client, token)
        assert response.status_code == 200, day
        token = client.cookies.get("refreshToken", path="/api/v1/auth")
        expected = min(clock.now + timedelta(days=7), family_end)
        assert token_row(database, token)["expires_at"] == expected, day
        assert f"max-age={int((expected - clock.now).total_seconds())}" in cookie_attributes(
            response
        )
    # On day 24 the idle window would end on day 31, so it stops at the day-30 family limit.
    assert token_row(database, token)["expires_at"] == family_end
    assert token_row(database, token)["family_expires_at"] == family_end


# --- refresh: rejected tokens ---------------------------------------------------------------


@pytest.mark.integration
def test_reusing_a_rotated_token_revokes_the_whole_family(app):
    client, database, _ = app
    _, _, stolen = sign_in(client, database)
    assert refresh(client, stolen).status_code == 200
    live = client.cookies.get("refreshToken", path="/api/v1/auth")

    reuse = refresh(client, stolen)

    assert reuse.status_code == 401
    assert reuse.json()["code"] == "AUTH_INVALID"
    assert set(reuse.json()) == {"code", "message", "requestId"}
    assert "set-cookie" not in reuse.headers
    assert all(row["revoked_at"] is not None for row in rows(database))
    assert len(rows(database)) == 2  # nothing new was issued
    assert refresh(client, live).status_code == 401  # the legitimate holder is cut off too


@pytest.mark.integration
def test_reuse_detection_leaves_other_families_alone(app):
    client, database, _ = app
    user_id, _, stolen = sign_in(client, database)
    other_device = insert_session(database, user_id)
    other_user, _, bystander = sign_in(client, database, email="bystander@example.com")
    assert refresh(client, stolen).status_code == 200
    assert refresh(client, stolen).status_code == 401

    other = token_row(database, other_device)
    assert other["revoked_at"] is None
    assert token_row(database, bystander)["revoked_at"] is None
    assert refresh(client, other_device).status_code == 200
    assert refresh(client, bystander).status_code == 200
    assert other_user != user_id


@pytest.mark.integration
def test_a_logged_out_token_is_refused_without_touching_other_families(app):
    client, database, _ = app
    user_id, _, token = sign_in(client, database)
    other_family = insert_session(database, user_id)
    assert logout(client, token).status_code == 204

    response = refresh(client, token)

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert token_row(database, other_family)["revoked_at"] is None
    assert len(rows(database)) == 2


@pytest.mark.integration
@pytest.mark.parametrize("token", [None, "", "short", "a" * 42, "a" * 44, "a" * 42 + "!", "é" * 43])
def test_a_missing_or_malformed_cookie_is_refused(app, token):
    client, database, _ = app
    sign_in(client, database)
    before = rows(database)
    headers = {} if token is None else {"Cookie": f"refreshToken={token}".encode()}
    client.cookies.clear()
    response = client.post("/api/v1/auth/refresh", headers={**headers, "Origin": ORIGIN})
    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert rows(database) == before


@pytest.mark.integration
def test_an_unknown_token_is_refused_and_creates_nothing(app):
    client, database, _ = app
    sign_in(client, database)
    before = rows(database)
    response = refresh(client, new_refresh_token().token)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert rows(database) == before


@pytest.mark.integration
def test_the_access_token_is_not_accepted_as_a_refresh_token(app):
    client, database, _ = app
    _, access, _ = sign_in(client, database)
    assert refresh(client, access).status_code == 401


@pytest.mark.integration
def test_an_idle_expired_token_is_refused_at_the_boundary(app):
    client, database, clock = app
    _, _, just_in_time = sign_in(client, database)
    _, _, too_late = sign_in(client, database, email="late@example.com")
    expires_at = NOW + timedelta(days=7)

    clock.now = expires_at - timedelta(seconds=1)
    assert refresh(client, just_in_time).status_code == 200

    clock.now = expires_at
    response = refresh(client, too_late)
    assert response.status_code == 401
    assert response.json()["code"] == "SESSION_EXPIRED"
    assert token_row(database, too_late)["revoked_at"] is None  # expiry alone changes nothing
    assert len(rows(database)) == 3


@pytest.mark.integration
def test_a_family_past_its_absolute_limit_is_refused(app):
    client, database, clock = app
    user_id = insert_user(database)
    token = insert_session(database, user_id, idle_days=7, family_days=7)
    clock.now = NOW + timedelta(days=7)
    response = refresh(client, token)
    assert response.status_code == 401
    assert response.json()["code"] == "SESSION_EXPIRED"
    assert len(rows(database)) == 1


@pytest.mark.integration
def test_a_family_limit_before_the_idle_limit_still_expires_the_session(app):
    client, database, clock = app
    user_id = insert_user(database)
    # The database forbids expires_at > family_expires_at, so equal limits is the tightest.
    token = insert_session(database, user_id, idle_days=3, family_days=3)
    clock.now = NOW + timedelta(days=3)
    assert refresh(client, token).json()["code"] == "SESSION_EXPIRED"
    clock.now = NOW + timedelta(days=3) - timedelta(seconds=1)
    assert refresh(client, token).status_code == 200


@pytest.mark.integration
def test_a_disabled_user_cannot_refresh_and_loses_the_session(app):
    client, database, _ = app
    user_id, _, token = sign_in(client, database)
    sql(
        database,
        "UPDATE commerce_identity.users SET status = 'DISABLED' WHERE id = :id",
        {"id": user_id},
    )

    response = refresh(client, token)

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert "set-cookie" not in response.headers
    assert len(rows(database)) == 1
    assert rows(database)[0]["revoked_at"] is not None  # the session is ended, not just refused


@pytest.mark.integration
def test_a_reenabled_user_does_not_get_a_revoked_session_back(app):
    client, database, _ = app
    user_id, _, token = sign_in(client, database)
    sql(
        database,
        "UPDATE commerce_identity.users SET status = 'DISABLED' WHERE id = :id",
        {"id": user_id},
    )
    assert refresh(client, token).status_code == 401
    sql(
        database,
        "UPDATE commerce_identity.users SET status = 'ACTIVE' WHERE id = :id",
        {"id": user_id},
    )
    assert refresh(client, token).status_code == 401


@pytest.mark.integration
def test_two_simultaneous_refreshes_of_one_token_end_the_session(app):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: refresh(client, token).status_code, range(2)))
    # No grace window: the loser is a reuse, which also revokes the winner's new token.
    assert codes == [200, 401]
    assert all(row["revoked_at"] is not None for row in rows(database))
    assert len(rows(database)) == 2


@pytest.mark.integration
def test_the_user_agent_is_cut_to_512_characters(app):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    assert refresh(client, token, headers={"User-Agent": "x" * 600}).status_code == 200
    newest = rows(database)[-1]
    assert newest["user_agent"] == "x" * auth_service.MAX_USER_AGENT_LENGTH


# --- refresh and logout: origin and configuration -------------------------------------------


BAD_ORIGINS = [
    None,
    "http://evil.example",
    "null",
    "",
    "http://localhost:3101",
    "https://localhost:3100",
    ORIGIN + "/",
]


@pytest.mark.integration
@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
@pytest.mark.parametrize("origin", BAD_ORIGINS)
def test_a_request_from_another_origin_changes_nothing(app, path, origin):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    before = rows(database)

    response = call(client, "POST", path, token=token, origin=origin)

    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert "set-cookie" not in response.headers
    assert rows(database) == before
    assert refresh(client, token).status_code == 200  # the token still works for its owner


@pytest.mark.integration
@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
def test_the_origin_is_checked_before_the_cookie(app, path):
    client, _, _ = app
    response = call(client, "POST", path, token=None, origin="http://evil.example")
    assert response.status_code == 403


@pytest.mark.integration
@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
def test_a_referer_is_accepted_when_there_is_no_origin(app, path):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    good = call(
        client, "POST", path, token=token, origin=None, headers={"Referer": ORIGIN + "/account"}
    )
    assert good.status_code in {200, 204}
    _, _, other = sign_in(client, database, email="two@example.com")
    bad = call(
        client,
        "POST",
        path,
        token=other,
        origin=None,
        headers={"Referer": "http://evil.example/account"},
    )
    assert bad.status_code == 403


@pytest.mark.integration
@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
def test_no_origin_is_trusted_unless_configured(identity_database, path):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    with TestClient(create_app(make_settings(identity_database), clock=lambda: NOW)) as client:
        _, _, token = sign_in(client, identity_database)
        assert call(client, "POST", path, token=token).status_code == 403


@pytest.mark.integration
def test_refresh_is_unavailable_without_a_signing_key(identity_database):
    settings = make_settings(
        identity_database, auth_trusted_origins=ORIGIN, jwt_private_key_pem=None
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        response = refresh(client, new_refresh_token().token)
        assert response.status_code == 503
        assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
        # Logout needs no signing key: it only revokes.
        assert logout(client, new_refresh_token().token).status_code == 204


@pytest.mark.integration
def test_cookie_endpoints_are_unavailable_when_auth_state_is_missing(identity_database):
    app = create_app(make_settings(identity_database, auth_trusted_origins=ORIGIN))
    with TestClient(app) as client:
        app.state.auth = None
        assert refresh(client, new_refresh_token().token).status_code == 503
        assert logout(client, new_refresh_token().token).status_code == 503
        assert me(client, "Bearer x").status_code == 503


# --- logout ---------------------------------------------------------------------------------


@pytest.mark.integration
def test_logout_revokes_the_family_and_expires_the_cookie(app):
    client, database, _ = app
    _, access, token = sign_in(client, database)

    response = logout(client, token)

    assert response.status_code == 204
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"
    attributes = cookie_attributes(response)
    assert 'refreshtoken=""' in attributes or "refreshtoken=" in attributes
    assert "max-age=0" in attributes
    assert {"httponly", "samesite=lax", "path=/api/v1/auth"} <= set(attributes)
    assert "secure" not in attributes
    assert token_row(database, token)["revoked_at"] == NOW
    assert token_row(database, token)["replaced_by_id"] is None
    assert refresh(client, token).status_code == 401
    # The Access Token already issued stays valid until it expires (IDN-07).
    assert me(client, f"Bearer {access}").status_code == 200


@pytest.mark.integration
def test_the_logout_cookie_has_the_secure_flag_when_configured(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(
        identity_database, auth_trusted_origins=ORIGIN, refresh_cookie_secure=True
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        _, _, token = sign_in(client, identity_database)
        assert "secure" in cookie_attributes(logout(client, token))


@pytest.mark.integration
def test_logout_removes_the_cookie_from_the_browser_jar(app):
    client, database, _ = app
    _, _, token = sign_in(client, database)
    assert client.cookies.get("refreshToken", path="/api/v1/auth") == token
    response = client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN})
    assert response.status_code == 204
    assert client.cookies.get("refreshToken", path="/api/v1/auth") is None


@pytest.mark.integration
def test_logout_ends_every_token_of_the_family_but_no_other_session(app):
    client, database, clock = app
    user_id, _, first = sign_in(client, database)
    assert refresh(client, first).status_code == 200
    second = client.cookies.get("refreshToken", path="/api/v1/auth")
    other_device = insert_session(database, user_id)
    other_user, _, bystander = sign_in(client, database, email="bystander@example.com")

    assert logout(client, second).status_code == 204

    family = [row for row in rows(database) if row["user_id"] == user_id][:2]
    assert len(family) == 2 and all(row["revoked_at"] is not None for row in family)
    assert token_row(database, other_device)["revoked_at"] is None
    assert token_row(database, bystander)["revoked_at"] is None
    assert other_user != user_id
    assert clock.now == NOW


@pytest.mark.integration
def test_logout_with_an_already_rotated_token_still_ends_the_family(app):
    client, database, _ = app
    _, _, old = sign_in(client, database)
    assert refresh(client, old).status_code == 200
    newest = client.cookies.get("refreshToken", path="/api/v1/auth")

    assert logout(client, old).status_code == 204

    assert all(row["revoked_at"] is not None for row in rows(database))
    assert refresh(client, newest).status_code == 401


@pytest.mark.integration
def test_logout_never_overwrites_an_earlier_revocation_time(app):
    client, database, clock = app
    _, _, token = sign_in(client, database)
    assert logout(client, token).status_code == 204
    clock.now = NOW + timedelta(hours=2)
    assert logout(client, token).status_code == 204
    assert token_row(database, token)["revoked_at"] == NOW


@pytest.mark.integration
@pytest.mark.parametrize("token", [None, "", "short", "a" * 44, "é" * 43])
def test_logout_without_a_usable_cookie_succeeds_and_changes_nothing(app, token):
    client, database, _ = app
    sign_in(client, database)
    before = rows(database)
    headers = {} if token is None else {"Cookie": f"refreshToken={token}".encode()}
    client.cookies.clear()
    response = client.post("/api/v1/auth/logout", headers={**headers, "Origin": ORIGIN})
    assert response.status_code == 204
    assert "max-age=0" in cookie_attributes(response)
    assert rows(database) == before


@pytest.mark.integration
def test_logout_with_an_unknown_token_succeeds_and_changes_nothing(app):
    client, database, _ = app
    sign_in(client, database)
    before = rows(database)
    response = logout(client, new_refresh_token().token)
    assert response.status_code == 204
    assert "max-age=0" in cookie_attributes(response)
    assert rows(database) == before


@pytest.mark.integration
def test_logout_racing_a_refresh_leaves_no_live_token(app):
    client, database, _ = app
    for round_number in range(4):
        _, _, token = sign_in(client, database, email=f"race{round_number}@example.com")
        with ThreadPoolExecutor(max_workers=2) as pool:
            refreshing = pool.submit(refresh, client, token)
            leaving = pool.submit(logout, client, token)
            assert leaving.result().status_code == 204
            assert refreshing.result().status_code in {200, 401}
        owned = [
            r for r in rows(database) if r["family_id"] == token_row(database, token)["family_id"]
        ]
        # Whichever ran first, logout must also have ended a token the refresh just made.
        assert all(row["revoked_at"] is not None for row in owned), round_number


# --- GET /users/me --------------------------------------------------------------------------


@pytest.mark.integration
def test_me_returns_the_current_user(app):
    client, database, _ = app
    user_id, access, _ = sign_in(client, database)
    response = me(client, f"Bearer {access}")
    assert response.status_code == 200
    assert response.json() == {
        "id": str(user_id),
        "email": EMAIL,
        "fullName": "Test User",
        "role": "CUSTOMER",
        "status": "ACTIVE",
        "emailVerified": False,
        "privacyPolicyVersion": None,
    }
    assert response.headers["cache-control"] == "no-store"
    assert "passwordHash" not in response.text and "argon2" not in response.text


@pytest.mark.integration
def test_me_reports_an_admin_role_for_inventory(app):
    client, database, _ = app
    user_id, access, _ = sign_in(client, database)
    sql(
        database,
        "UPDATE commerce_identity.users SET role = 'ADMIN' WHERE id = :id",
        {"id": user_id},
    )
    assert me(client, f"Bearer {access}").json()["role"] == "ADMIN"


@pytest.mark.integration
def test_me_shows_a_disabled_user_with_its_status(app):
    client, database, _ = app
    user_id, access, _ = sign_in(client, database)
    sql(
        database,
        "UPDATE commerce_identity.users SET status = 'DISABLED' WHERE id = :id",
        {"id": user_id},
    )
    response = me(client, f"Bearer {access}")
    assert response.status_code == 200
    assert response.json()["status"] == "DISABLED"
    assert response.json()["id"] == str(user_id)


@pytest.mark.integration
def test_me_accepts_a_lowercase_scheme(app):
    client, database, _ = app
    _, access, _ = sign_in(client, database)
    assert me(client, f"bearer {access}").status_code == 200
    assert me(client, f"BEARER {access}").status_code == 200


def signer(*, key=None, issuer=ISSUER, clock=lambda: NOW):
    private = key or load_private_key(PEM)
    return AccessTokenService(private_key=private, issuer=issuer, clock=clock)


@pytest.mark.integration
@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Bearer  ",
        "Basic abc",
        "Token abc",
        "abc",
        "Bearer a b",
        "Bearer not-a-jwt",
        "Bearer a.b.c",
        "Bearer " + "x" * 5000,
    ],
)
def test_me_rejects_a_missing_or_malformed_credential(app, header):
    client, database, _ = app
    sign_in(client, database)
    response = me(client, header)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID"
    assert set(response.json()) == {"code", "message", "requestId"}


@pytest.mark.integration
@pytest.mark.parametrize(
    "template",
    [
        "Basic {token}",
        "Token {token}",
        "Bearer: {token}",
        "{token}",
        "Bearer {token} extra",
        "Bearer  {token}",
        "Bearer {token} ",
        "Bearer\t{token}",
    ],
)
def test_me_needs_the_exact_bearer_form_even_for_a_valid_token(app, template):
    client, database, _ = app
    _, access, _ = sign_in(client, database)
    assert me(client, template.format(token=access)).status_code == 401


@pytest.mark.integration
def test_me_rejects_tokens_that_this_service_did_not_issue_or_that_expired(app):
    client, database, _ = app
    user_id = insert_user(database)
    foreign_key = load_private_key(
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode()
    )
    bad = {
        "other key": signer(key=foreign_key).issue(user_id).token,
        "other issuer": signer(issuer="someone-else").issue(user_id).token,
        "expired": signer(clock=lambda: NOW - timedelta(hours=1)).issue(user_id).token,
    }
    for reason, token in bad.items():
        response = me(client, f"Bearer {token}")
        assert (response.status_code, response.json()["code"]) == (401, "AUTH_INVALID"), reason


@pytest.mark.integration
def test_me_rejects_a_token_for_a_user_that_does_not_exist(app):
    client, _, _ = app
    token = signer().issue(uuid4()).token
    response = me(client, f"Bearer {token}")
    assert (response.status_code, response.json()["code"]) == (401, "AUTH_INVALID")


@pytest.mark.integration
def test_me_is_unavailable_without_a_signing_key(identity_database):
    settings = make_settings(identity_database, jwt_private_key_pem=None)
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        response = me(client, "Bearer x")
    assert (response.status_code, response.json()["code"]) == (503, "DEPENDENCY_UNAVAILABLE")


@pytest.mark.integration
def test_me_ignores_a_refresh_cookie_and_needs_no_origin(app):
    client, database, _ = app
    _, access, token = sign_in(client, database)
    response = call(client, "GET", "/api/v1/users/me", token=token, origin=None)
    assert response.status_code == 401  # a cookie is not a credential for this endpoint
    assert me(client, f"Bearer {access}").status_code == 200


# --- no database access for requests that cannot succeed ------------------------------------


class ExplodingSession:
    """Any use means the code touched the database."""

    def begin(self):
        raise AssertionError("database used")

    async def execute(self, *args, **kwargs):
        raise AssertionError("database used")


def run(coroutine):
    return asyncio.run(coroutine)


@pytest.mark.parametrize("token", [None, "", "short", "a" * 44, "é" * 43, "a" * 42 + "="])
def test_a_malformed_refresh_token_never_reaches_the_database(token):
    service = AccessTokenService(private_key=load_private_key(PEM), issuer=ISSUER)
    with pytest.raises(auth_service.ServiceError) as caught:
        run(
            auth_service.refresh_session(
                ExplodingSession(), token=token, user_agent=None, access_tokens=service
            )
        )
    assert (caught.value.status, caught.value.code) == (401, "AUTH_INVALID")


def test_logout_with_a_malformed_token_never_reaches_the_database():
    run(auth_service.logout_session(ExplodingSession(), token="short"))
    run(auth_service.logout_session(ExplodingSession(), token=None))


def test_an_invalid_bearer_never_reaches_the_database():
    service = AccessTokenService(private_key=load_private_key(PEM), issuer=ISSUER)
    for header in [None, "Basic x", "Bearer", "Bearer a b", "Bearer not-a-jwt"]:
        with pytest.raises(auth_service.ServiceError) as caught:
            run(
                auth_service.get_current_user(
                    ExplodingSession(), authorization=header, access_tokens=service
                )
            )
        assert caught.value.status == 401
