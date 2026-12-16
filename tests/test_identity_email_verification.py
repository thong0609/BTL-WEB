"""Email verification (DEC-33) against a disposable PostgreSQL (``--run-postgres``)."""

import hashlib
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    identity_database,
    insert_user,
    make_settings,
    sql,
)
from test_identity_password_reset import ORIGIN, Clock, Outbox

from commerce_identity.main import create_app
from commerce_identity.verify_mail import deliverable

EMAIL = "khach@commerce.vn"
REGISTER = "/api/v1/auth/register"
VERIFY = "/api/v1/auth/email/verify"
RESEND = "/api/v1/users/me/email-verification"
MARK = "/api/v1/admin/users/email-verification"
TOKEN_IN_LINK = re.compile(r"/verify-email#token=([A-Za-z0-9_-]{43})")


@pytest.fixture
def app(identity_database):  # noqa: F811
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, outbox = Clock(), Outbox()
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    with TestClient(create_app(settings, clock=clock, mail_transport=outbox)) as client:
        yield client, identity_database, clock, outbox


def tokens(outbox):
    return [
        TOKEN_IN_LINK.search(m.get_body(("plain",)).get_content()).group(1) for m in outbox.messages
    ]


def register(client, email=EMAIL, **extra):
    body = {
        "email": email,
        "fullName": "Khách Thử",
        "password": PASSWORD,
        "acceptedPolicyVersion": "2026-12-16",
        **extra,
    }
    return client.post(REGISTER, json=body)


def bearer(client, email=EMAIL):
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def me(client, headers):
    return client.get("/api/v1/users/me", headers=headers).json()


def verified_at(database, email=EMAIL):
    rows = sql(
        database,
        "SELECT email_verified_at FROM commerce_identity.users WHERE email = :email",
        {"email": email},
    )
    return rows[0]["email_verified_at"]


@pytest.mark.integration
def test_register_sends_a_link_that_verifies_once_and_only_its_hash_is_stored(app):
    client, database, clock, outbox = app
    response = register(client, locale="en")
    assert response.status_code == 201 and response.json()["emailVerified"] is False
    [message] = outbox.messages
    assert message["To"] == EMAIL and message["Subject"] == "Verify your email"
    [token] = tokens(outbox)
    assert f"{ORIGIN}/verify-email#token={token}" in message.get_body(("plain",)).get_content()
    [row] = sql(database, "SELECT * FROM commerce_identity.email_verification_tokens")
    assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert row["expires_at"] == NOW + timedelta(hours=24)

    headers = bearer(client)
    assert me(client, headers)["emailVerified"] is False
    clock.now = NOW + timedelta(hours=1)
    response = client.post(VERIFY, json={"token": token})
    assert response.status_code == 204 and response.headers["cache-control"] == "no-store"
    assert verified_at(database) == NOW + timedelta(hours=1)
    assert me(client, headers)["emailVerified"] is True
    # A second click on the same email is not an error, and changes nothing.
    assert client.post(VERIFY, json={"token": token}).status_code == 204
    assert verified_at(database) == NOW + timedelta(hours=1)


@pytest.mark.integration
def test_dead_links_get_the_same_400(app):
    client, database, clock, outbox = app
    register(client)
    headers = bearer(client)
    [first] = tokens(outbox)
    assert client.post(RESEND, json={}, headers=headers).status_code == 202
    second = tokens(outbox)[1]
    expected = {"code": "VERIFY_LINK_INVALID"}
    # Replaced by the newer link, never issued, malformed, then expired.
    for token in (first, "A" * 43, "short"):
        response = client.post(VERIFY, json={"token": token})
        assert response.status_code == 400 and expected.items() <= response.json().items()
    clock.now = NOW + timedelta(hours=24)
    assert client.post(VERIFY, json={"token": second}).status_code == 400
    assert verified_at(database) is None


@pytest.mark.integration
def test_resend_is_refused_once_verified_and_shares_the_email_limit(app):
    client, database, _clock, outbox = app
    register(client)
    headers = bearer(client)
    assert [client.post(RESEND, json={}, headers=headers).status_code for _ in range(4)] == [
        202,
        202,
        202,
        429,
    ]
    assert len(outbox.messages) == 4  # the one at sign-up and three more
    assert client.post(RESEND, json={}).status_code == 401
    client.post(VERIFY, json={"token": tokens(outbox)[-1]})
    other = register(client, "lan@commerce.vn")
    assert other.status_code == 201
    lan = bearer(client, "lan@commerce.vn")
    client.post(VERIFY, json={"token": tokens(outbox)[-1]})
    response = client.post(RESEND, json={}, headers=lan)
    assert response.status_code == 409 and response.json()["code"] == "EMAIL_ALREADY_VERIFIED"


@pytest.mark.integration
def test_reserved_domains_get_no_email_and_an_admin_can_vouch(app):
    client, database, _clock, outbox = app
    assert register(client, "demo@example.com").status_code == 201
    assert outbox.messages == []
    customer = bearer(client, "demo@example.com")
    body = {"email": "demo@example.com"}
    assert client.post(MARK, json=body, headers=customer).status_code == 403
    admin_id = insert_user(database, email="admin@commerce.vn")
    sql(
        database,
        "UPDATE commerce_identity.users SET role = 'ADMIN' WHERE id = :id",
        {"id": admin_id},
    )
    admin = bearer(client, "admin@commerce.vn")
    assert client.post(MARK, json={"email": "nobody@commerce.vn"}, headers=admin).status_code == 404
    assert client.post(MARK, json=body, headers=admin).status_code == 204
    assert me(client, customer)["emailVerified"] is True


@pytest.mark.integration
def test_a_password_reset_proves_the_mailbox_too(app):
    client, database, _clock, outbox = app
    register(client)
    outbox.messages.clear()
    assert client.post("/api/v1/auth/password/forgot", json={"email": EMAIL}).status_code == 202
    token = re.search(
        r"#token=([A-Za-z0-9_-]{43})", outbox.messages[0].get_body(("plain",)).get_content()
    ).group(1)
    response = client.post(
        "/api/v1/auth/password/reset", json={"token": token, "password": "a brand new passphrase"}
    )
    assert response.status_code == 204
    assert verified_at(database) is not None


def test_only_reserved_example_domains_are_skipped():
    assert not deliverable("a@example.com")
    assert not deliverable("a@Example.ORG")
    assert not deliverable("a@shop.test")
    assert not deliverable("a@test")
    assert not deliverable("a@x.invalid")
    assert deliverable("a@gmail.com")
    assert deliverable("a@example.com.vn")
    assert deliverable("a@notexample.com")
