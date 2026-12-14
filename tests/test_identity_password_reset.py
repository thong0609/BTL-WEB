"""Forgotten password against a disposable PostgreSQL (``--run-postgres``)."""

import hashlib
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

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

from commerce_identity.main import create_app

ORIGIN = "http://localhost:3100"
EMAIL = "user@example.com"
NEW_PASSWORD = "a brand new passphrase"
FORGOT = "/api/v1/auth/password/forgot"
RESET = "/api/v1/auth/password/reset"
TOKEN_IN_LINK = re.compile(r"/reset-password#token=([A-Za-z0-9_-]{43})")


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class Outbox:
    """Keeps the messages instead of sending them. ``fail`` makes every send raise."""

    def __init__(self) -> None:
        self.messages = []
        self.fail = False

    async def send(self, message):
        if self.fail:
            raise ConnectionRefusedError("smtp down for user@example.com")
        self.messages.append(message)

    def tokens(self):
        return [
            TOKEN_IN_LINK.search(m.get_body(("plain",)).get_content()).group(1)
            for m in self.messages
        ]


@pytest.fixture
def app(identity_database):  # noqa: F811
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, outbox = Clock(), Outbox()
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    with TestClient(create_app(settings, clock=clock, mail_transport=outbox)) as client:
        yield client, identity_database, clock, outbox


def forgot(client, email=EMAIL, **extra):
    return client.post(FORGOT, json={"email": email, **extra})


def reset(client, token, password=NEW_PASSWORD):
    return client.post(RESET, json={"token": token, "password": password})


def login(client, password, email=EMAIL):
    client.cookies.clear()
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def links(database):
    return sql(
        database,
        "SELECT * FROM commerce_identity.password_reset_tokens ORDER BY created_at, expires_at",
    )


# --- asking for a link ----------------------------------------------------------------------


@pytest.mark.integration
def test_forgot_sends_one_link_and_stores_only_its_hash(app):
    client, database, _clock, outbox = app
    insert_user(database)
    response = forgot(client, "  User@Example.com ")
    assert response.status_code == 202 and response.content == b""
    assert response.headers["cache-control"] == "no-store"

    [message] = outbox.messages
    assert message["To"] == EMAIL
    assert message["Subject"] == "Đặt lại mật khẩu"
    [token] = outbox.tokens()
    assert f"{ORIGIN}/reset-password#token={token}" in message.get_body(("plain",)).get_content()
    [row] = links(database)
    assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert row["expires_at"] == NOW + timedelta(minutes=30)
    assert row["used_at"] is None


@pytest.mark.integration
def test_english_page_gets_an_english_email(app):
    client, database, _clock, outbox = app
    insert_user(database)
    assert forgot(client, locale="en").status_code == 202
    assert outbox.messages[0]["Subject"] == "Reset your password"


@pytest.mark.integration
@pytest.mark.parametrize("status", [None, "DISABLED"])
def test_unknown_or_disabled_email_gets_the_same_answer_and_no_email(app, status):
    client, database, _clock, outbox = app
    if status:
        insert_user(database, status=status)
    response = forgot(client)
    assert (response.status_code, response.content) == (202, b"")
    assert response.headers["cache-control"] == "no-store"
    assert outbox.messages == [] and links(database) == []


@pytest.mark.integration
def test_the_limit_counts_every_request_whether_or_not_the_email_exists(app):
    client, database, _clock, outbox = app
    insert_user(database)
    for email in (EMAIL, "nobody@example.com"):
        assert [forgot(client, email).status_code for _ in range(4)] == [202, 202, 202, 429]
    assert len(outbox.messages) == 3


@pytest.mark.integration
def test_a_failed_send_still_answers_202_and_logs_no_address_or_link(app, caplog):
    client, database, _clock, outbox = app
    insert_user(database)
    outbox.fail = True
    with caplog.at_level(logging.DEBUG):
        assert forgot(client).status_code == 202
    assert "ConnectionRefusedError" in caplog.text
    assert EMAIL not in caplog.text and "token" not in caplog.text.lower()


# --- using the link -------------------------------------------------------------------------


@pytest.mark.integration
def test_reset_sets_the_password_and_signs_out_every_session(app):
    client, database, _clock, outbox = app
    insert_user(database)
    assert login(client, PASSWORD).status_code == 200
    old_refresh = client.cookies.get("refreshToken")
    forgot(client)
    [token] = outbox.tokens()

    response = reset(client, token)
    assert response.status_code == 204 and response.headers["cache-control"] == "no-store"
    assert login(client, PASSWORD).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200
    client.cookies.clear()
    stale = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refreshToken={old_refresh}", "Origin": ORIGIN},
    )
    assert stale.status_code == 401
    assert links(database)[0]["used_at"] == NOW


@pytest.mark.integration
def test_a_link_works_once(app):
    client, database, _clock, outbox = app
    insert_user(database)
    forgot(client)
    [token] = outbox.tokens()
    assert reset(client, token).status_code == 204
    again = reset(client, token, "yet another passphrase")
    assert again.status_code == 400 and again.json()["code"] == "RESET_LINK_INVALID"
    assert login(client, NEW_PASSWORD).status_code == 200


@pytest.mark.integration
def test_a_link_expires_after_thirty_minutes(app):
    client, database, clock, outbox = app
    insert_user(database)
    forgot(client)
    [token] = outbox.tokens()
    clock.now = NOW + timedelta(minutes=30)
    assert reset(client, token).json()["code"] == "RESET_LINK_INVALID"
    assert login(client, PASSWORD).status_code == 200


@pytest.mark.integration
def test_only_the_newest_link_works(app):
    client, database, _clock, outbox = app
    insert_user(database)
    forgot(client)
    forgot(client)
    older, newer = outbox.tokens()
    assert reset(client, older).status_code == 400
    assert reset(client, newer).status_code == 204


@pytest.mark.integration
def test_a_disabled_account_cannot_use_a_link_issued_before(app):
    client, database, _clock, outbox = app
    insert_user(database)
    forgot(client)
    [token] = outbox.tokens()
    sql(database, "UPDATE commerce_identity.users SET status = 'DISABLED'")
    assert reset(client, token).json()["code"] == "RESET_LINK_INVALID"


@pytest.mark.integration
def test_a_google_only_account_can_set_a_password(app):
    client, database, _clock, outbox = app
    insert_user(database, password=None)
    forgot(client)
    [token] = outbox.tokens()
    assert reset(client, token).status_code == 204
    assert login(client, NEW_PASSWORD).status_code == 200


@pytest.mark.integration
@pytest.mark.parametrize("token", ["", "x" * 43 + "!", "short", "A" * 43])
def test_values_that_are_not_a_live_link_get_the_same_400(app, token):
    client, _database, _clock, _outbox = app
    response = reset(client, token)
    assert response.status_code == 400
    # A blank value fails the schema; every other one gets the link answer.
    assert response.json()["code"] in {"RESET_LINK_INVALID", "VALIDATION_ERROR"}


@pytest.mark.integration
def test_the_new_password_follows_the_registration_rules(app):
    client, database, _clock, outbox = app
    insert_user(database)
    forgot(client)
    [token] = outbox.tokens()
    assert reset(client, token, "a" * 9).status_code == 400
    assert reset(client, token).status_code == 204  # the link was not spent


@pytest.mark.integration
def test_two_resets_with_one_link_at_once_let_one_through(app):
    client, database, _clock, outbox = app
    insert_user(database)
    forgot(client)
    [token] = outbox.tokens()
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(lambda _: reset(client, token).status_code, range(4)))
    assert sorted(codes) == [204, 400, 400, 400]
