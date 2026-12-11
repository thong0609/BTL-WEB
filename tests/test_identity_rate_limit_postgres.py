"""Login rate limit with the real login service: PostgreSQL and real Argon2 (``--run-postgres``).

The API tests in ``test_identity_rate_limit_api.py`` replace the services with fakes. These
tests keep the fakes out, so a changed error code or status in ``auth_service`` shows up here.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as the other identity tests).
# ruff: noqa: F811

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    count,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity.main import create_app

LOGIN = "/api/v1/auth/login"
WRONG = "not the password"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def limited(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock = Clock()
    with TestClient(create_app(make_settings(identity_database), clock=clock)) as client:
        yield client, identity_database, clock


def login(client, email="user@example.com", password=WRONG):
    return client.post(LOGIN, json={"email": email, "password": password})


@pytest.mark.integration
def test_eleventh_wrong_password_is_429_and_the_window_ends(limited):
    client, database, clock = limited
    insert_user(database)
    for _ in range(10):
        assert login(client).status_code == 401
    refused = login(client)
    assert refused.status_code == 429
    assert refused.json()["code"] == "RATE_LIMITED"
    assert refused.json()["details"] == {"retryAfterSeconds": 900}
    assert refused.headers["Retry-After"] == "900"
    assert refused.headers["Cache-Control"] == "no-store"
    # Even the right password is refused while the key is limited, and no session is opened.
    assert login(client, password=PASSWORD).status_code == 429
    assert count(database, "refresh_sessions") == 0
    clock.advance(seconds=900)
    assert login(client, password=PASSWORD).status_code == 200
    assert count(database, "refresh_sessions") == 1


@pytest.mark.integration
def test_a_correct_login_clears_the_counter(limited):
    client, database, _clock = limited
    insert_user(database)
    for _ in range(9):
        assert login(client).status_code == 401
    assert login(client, password=PASSWORD).status_code == 200
    for _ in range(10):
        assert login(client).status_code == 401
    assert login(client).status_code == 429


@pytest.mark.integration
def test_429_is_the_same_for_a_registered_and_an_unregistered_email(limited):
    client, database, _clock = limited
    insert_user(database)
    for _ in range(10):
        assert login(client, "user@example.com").status_code == 401
        assert login(client, "nobody@example.com").status_code == 401
    known = login(client, "USER@example.com")  # another spelling shares the counter
    unknown = login(client, "nobody@example.com")
    assert known.status_code == unknown.status_code == 429
    strip = lambda response: {k: v for k, v in response.json().items() if k != "requestId"}  # noqa: E731
    assert strip(known) == strip(unknown)
    assert known.headers["Retry-After"] == unknown.headers["Retry-After"]


@pytest.mark.integration
def test_a_disabled_account_with_the_right_password_is_not_counted(limited):
    client, database, _clock = limited
    insert_user(database, status="DISABLED")
    for _ in range(12):
        assert login(client, password=PASSWORD).status_code == 403
    assert login(client).status_code == 401  # first counted attempt, not a 429
