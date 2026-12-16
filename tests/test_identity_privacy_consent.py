"""Consent to the privacy policy (DEC-35) against a disposable PostgreSQL (``--run-postgres``)."""

from datetime import timedelta

import pytest
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    identity_database,
    insert_user,
    register_body,
    sql,
)
from test_identity_email_verification import app, bearer, me  # noqa: F401

CONSENT = "/api/v1/users/me/privacy-consent"


def consent(database, email="user@example.com"):
    return sql(
        database,
        "SELECT privacy_consent_at, privacy_policy_version FROM commerce_identity.users"
        " WHERE email = :email",
        {"email": email},
    )[0]


@pytest.mark.integration
def test_register_needs_the_agreed_policy_version_and_stores_it(app):  # noqa: F811
    client, database, _clock, _outbox = app
    for bad in ({"acceptedPolicyVersion": None}, {"acceptedPolicyVersion": "yes"}, {}):
        body = {**register_body(), **bad}
        if not bad:
            body.pop("acceptedPolicyVersion")
        assert client.post("/api/v1/auth/register", json=body).status_code == 400
    response = client.post("/api/v1/auth/register", json=register_body())
    assert response.status_code == 201
    assert response.json()["privacyPolicyVersion"] == "2026-12-16"
    row = consent(database)
    assert row["privacy_policy_version"] == "2026-12-16" and row["privacy_consent_at"] is not None


@pytest.mark.integration
def test_an_older_account_is_asked_and_its_agreement_is_recorded(app):  # noqa: F811
    client, database, clock, _outbox = app
    insert_user(database)
    headers = bearer(client, "user@example.com")
    assert me(client, headers)["privacyPolicyVersion"] is None
    assert client.post(CONSENT, json={"policyVersion": "2026-12-16"}).status_code == 401
    assert client.post(CONSENT, json={"policyVersion": "16/12"}, headers=headers).status_code == 400
    clock.now = NOW + timedelta(minutes=5)
    response = client.post(CONSENT, json={"policyVersion": "2026-12-16"}, headers=headers)
    assert response.status_code == 204 and response.headers["cache-control"] == "no-store"
    assert me(client, headers)["privacyPolicyVersion"] == "2026-12-16"
    assert consent(database)["privacy_consent_at"] == NOW + timedelta(minutes=5)
