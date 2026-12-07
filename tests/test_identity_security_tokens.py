"""Security tests for Access Tokens and Refresh Tokens (AT-01, AT-02), with a database.

Part one forges and mangles Access Tokens; part two attacks the refresh cookie; part three runs
a seeded random sequence of operations against a small model of the session rules and checks
the database invariants after every step. All of it needs ``--run-postgres``.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import base64
import hashlib
import hmac
import json
import random
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError
from test_identity_auth_api import (  # noqa: F401
    ISSUER,
    NOW,
    PASSWORD,
    PRIVATE_KEY,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity.access_tokens import AccessTokenService
from commerce_identity.main import create_app

ORIGIN = "http://localhost:3100"
EMAIL = "user@example.com"
ME = "/api/v1/users/me"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
LOGIN = "/api/v1/auth/login"
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_PEM = PRIVATE_KEY.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
)
PUBLIC_DER = PRIVATE_KEY.public_key().public_bytes(
    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def env(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock = Clock()
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    with TestClient(create_app(settings, clock=clock)) as client:
        yield client, identity_database, clock


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def compact(header: dict, payload: dict, signature: bytes = b"") -> str:
    parts = [b64(json.dumps(header).encode()), b64(json.dumps(payload).encode())]
    return ".".join([*parts, b64(signature)])


def login(client, email=EMAIL, password=PASSWORD):
    client.cookies.clear()
    response = client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["accessToken"], client.cookies.get("refreshToken")


def get_me(client, authorization=None, *, headers=None, **kwargs):
    client.cookies.clear()
    sent = list(headers or [])
    if authorization is not None:
        sent.append(("Authorization", authorization))
    return client.get(ME, headers=sent, **kwargs)


def refresh(client, token, *, extra=None, **kwargs):
    client.cookies.clear()
    headers = {"Origin": ORIGIN, **(extra or {})}
    if token is not None:
        headers["Cookie"] = f"refreshToken={token}"
    return client.post(REFRESH, headers=headers, **kwargs)


def logout(client, token):
    client.cookies.clear()
    return client.post(LOGOUT, headers={"Origin": ORIGIN, "Cookie": f"refreshToken={token}"})


def rows(database, where="TRUE"):
    return sql(
        database,
        f"SELECT * FROM commerce_identity.refresh_sessions WHERE {where} ORDER BY created_at, id",
    )


def assert_invalid_token(response):
    assert response.status_code == 401, response.text
    assert response.json()["code"] == "AUTH_INVALID"
    assert set(response.json()) == {"code", "message", "requestId"}
    assert response.json()["message"] == "Invalid access token"


# =============================================================================================
# Access Token
# =============================================================================================


def forged_tokens(user_id: UUID, kid: str, valid: str) -> dict[str, str]:
    """Tokens that look right and must all be refused. ``valid`` is a real token of the user."""
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": str(user_id), "iat": now, "exp": now + 300}
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    head, body, signature = valid.split(".")

    def signed(key=PRIVATE_KEY, *, hdr=None, **change):
        """A token with a real RS256 signature over whatever header and claims are given."""
        payload = {**claims, **change}
        payload = {name: value for name, value in payload.items() if value is not None}
        head_part = {"alg": "RS256", "typ": "JWT", **(hdr if hdr is not None else {"kid": kid})}
        signing = ".".join([b64(json.dumps(head_part).encode()), b64(json.dumps(payload).encode())])
        signature_bytes = key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{signing}.{b64(signature_bytes)}"

    def hmac_token(secret: bytes, name="HS256") -> str:
        signing = ".".join(
            [b64(json.dumps({**header, "alg": name}).encode()), b64(json.dumps(claims).encode())]
        )
        mac = hmac.new(secret, signing.encode(), hashlib.sha256).digest()
        return f"{signing}.{b64(mac)}"

    none_head = b64(json.dumps({**header, "alg": "none"}).encode())
    other_user = b64(json.dumps({**claims, "sub": str(uuid4())}).encode())
    longer = b64(json.dumps({**claims, "exp": now + 10**9}).encode())
    flipped = bytearray(base64.urlsafe_b64decode(signature + "=="))
    flipped[0] ^= 1
    tampered_last = bytearray(base64.urlsafe_b64decode(signature + "=="))
    tampered_last[-1] ^= 0x80
    other_key_public = OTHER_KEY.public_key().public_numbers()
    attacker_jwk = {
        "kty": "RSA",
        "n": b64(other_key_public.n.to_bytes(256, "big")),
        "e": b64(other_key_public.e.to_bytes(3, "big")),
    }
    return {
        "alg-none": compact({**header, "alg": "none"}, claims),
        "alg-None": compact({**header, "alg": "None"}, claims),
        "alg-NONE-with-signature": compact({**header, "alg": "NONE"}, claims, b"x" * 256),
        "alg-none-real-signature": f"{none_head}.{body}.{signature}",
        "alg-empty": compact({**header, "alg": ""}, claims, b"x" * 256),
        "alg-missing": compact({"typ": "JWT", "kid": kid}, claims, b"x" * 256),
        "hs256-with-public-pem": hmac_token(PUBLIC_PEM),
        "hs256-with-public-der": hmac_token(PUBLIC_DER),
        "hs256-with-public-pem-stripped": hmac_token(PUBLIC_PEM.strip()),
        "hs384-with-public-pem": hmac_token(PUBLIC_PEM, "HS384"),
        "rs256-signed-by-another-key-same-kid": signed(OTHER_KEY),
        "rs256-signed-by-another-key-own-kid": signed(OTHER_KEY, hdr={"kid": "other"}),
        "rs256-signed-by-another-key-no-kid": signed(OTHER_KEY, hdr={}),
        "embedded-jwk": signed(OTHER_KEY, hdr={"kid": kid, "jwk": attacker_jwk}),
        "embedded-jku": signed(OTHER_KEY, hdr={"kid": kid, "jku": "http://evil.example/keys"}),
        "embedded-x5u": signed(OTHER_KEY, hdr={"kid": kid, "x5u": "http://evil.example/cert"}),
        "kid-unknown": signed(hdr={"kid": "a" * 43}),
        "kid-missing": signed(hdr={}),
        "kid-empty": signed(hdr={"kid": ""}),
        "kid-number": signed(hdr={"kid": 1}),
        "kid-list": signed(hdr={"kid": [kid]}),
        "kid-with-suffix": signed(hdr={"kid": kid + "x"}),
        "kid-uppercase": signed(hdr={"kid": kid.upper()}),
        "payload-of-another-user-old-signature": f"{head}.{other_user}.{signature}",
        "payload-with-later-expiry-old-signature": f"{head}.{longer}.{signature}",
        "signature-bit-flipped-first": f"{head}.{body}.{b64(bytes(flipped))}",
        "signature-bit-flipped-last": f"{head}.{body}.{b64(bytes(tampered_last))}",
        "signature-truncated": f"{head}.{body}.{signature[:-4]}",
        "signature-extended": f"{head}.{body}.{signature}AAAA",
        "signature-empty": f"{head}.{body}.",
        "two-segments": f"{head}.{body}",
        "four-segments": f"{head}.{body}.{signature}.{signature}",
        "one-segment": head,
        "issuer-wrong": signed(iss="https://evil.example"),
        "issuer-case": signed(iss=ISSUER.upper()),
        "issuer-suffix": signed(iss=ISSUER + "x"),
        "issuer-list": signed(iss=[ISSUER]),
        "issuer-missing": signed(iss=None),
        "issuer-empty": signed(iss=""),
        "expired-one-second-ago": signed(exp=now - 1),
        "expired-long-ago": signed(iat=now - 7200, exp=now - 3600),
        "expiry-missing": signed(exp=None),
        "expiry-string": signed(exp=str(now + 300)),
        "issued-in-the-future": signed(iat=now + 3600, exp=now + 4500),
        "issued-at-missing": signed(iat=None),
        "not-before-in-the-future": signed(nbf=now + 3600),
        "audience-present": signed(aud="someone-else"),
        "subject-missing": signed(sub=None),
        "subject-empty": signed(sub=""),
        "subject-not-a-uuid": signed(sub="admin"),
        "subject-sql": signed(sub="' OR '1'='1"),
        "subject-number": signed(sub=1),
        "subject-list": signed(sub=[str(user_id)]),
        "subject-null-byte": signed(sub=str(user_id) + "\x00"),
        "subject-unknown-user": signed(sub=str(uuid4())),
        "nil-uuid-subject": signed(sub=str(UUID(int=0))),
    }


FORGED = sorted(forged_tokens(uuid4(), "k", "AAAA.AAAA.AAAAAAAA"))


@pytest.fixture
def signed_in(env):
    client, database, clock = env
    user_id = insert_user(database)
    access, refresh_token = login(client)
    return client, database, clock, user_id, access, refresh_token


@pytest.mark.integration
@pytest.mark.parametrize("name", FORGED)
def test_a_forged_or_mangled_access_token_is_refused(signed_in, name):
    client, database, _, user_id, access, _ = signed_in
    kid = jwt.get_unverified_header(access)["kid"]
    token = forged_tokens(user_id, kid, access)[name]
    assert_invalid_token(get_me(client, f"Bearer {token}"))
    # The control: the untouched token still works, so the refusals above are about the token.
    assert get_me(client, f"Bearer {access}").status_code == 200


@pytest.mark.integration
def test_a_fresh_correctly_signed_token_is_the_only_kind_that_passes(signed_in):
    client, _, _, user_id, access, _ = signed_in
    kid = jwt.get_unverified_header(access)["kid"]
    now = int(time.time())
    good = jwt.encode(
        {"iss": ISSUER, "sub": str(user_id), "iat": now, "exp": now + 300},
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": kid},
    )
    response = get_me(client, f"Bearer {good}")
    assert response.status_code == 200
    assert response.json()["id"] == str(user_id)


@pytest.mark.integration
def test_claims_in_a_token_never_decide_the_role_or_status(signed_in):
    client, database, _, user_id, access, _ = signed_in
    kid = jwt.get_unverified_header(access)["kid"]
    now = int(time.time())
    greedy = jwt.encode(
        {
            "iss": ISSUER,
            "sub": str(user_id),
            "iat": now,
            "exp": now + 300,
            "role": "ADMIN",
            "roles": ["ADMIN"],
            "status": "ACTIVE",
            "is_admin": True,
            "scope": "admin",
        },
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": kid},
    )
    body = get_me(client, f"Bearer {greedy}").json()
    assert (body["role"], body["status"]) == ("CUSTOMER", "ACTIVE")
    # Role and status are read from the database on every request.
    sql(database, "UPDATE commerce_identity.users SET role='ADMIN', status='DISABLED'")
    changed = get_me(client, f"Bearer {access}").json()
    assert (changed["role"], changed["status"]) == ("ADMIN", "DISABLED")


@pytest.mark.integration
def test_a_token_of_a_user_that_no_longer_exists_is_refused(env):
    client, database, clock = env
    user_id = insert_user(database)
    service = AccessTokenService(private_key=PRIVATE_KEY, issuer=ISSUER)
    token = service.issue(user_id).token
    assert get_me(client, f"Bearer {token}").status_code == 200
    sql(database, "DELETE FROM commerce_identity.users")
    assert_invalid_token(get_me(client, f"Bearer {token}"))


@pytest.mark.integration
def test_a_token_from_the_clock_in_the_future_or_past_is_refused(env):
    client, database, _ = env
    user_id = insert_user(database)
    for offset in (timedelta(hours=1), timedelta(seconds=-901), timedelta(days=-1)):
        service = AccessTokenService(
            private_key=PRIVATE_KEY,
            issuer=ISSUER,
            clock=lambda o=offset: datetime.now(NOW.tzinfo) + o,
        )
        assert_invalid_token(get_me(client, f"Bearer {service.issue(user_id).token}"))


@pytest.mark.integration
@pytest.mark.parametrize("size", [10_000, 200_000, 2_000_000])
def test_an_enormous_token_is_refused_cleanly(signed_in, size):
    client, *_ = signed_in
    assert_invalid_token(get_me(client, "Bearer " + "a" * size))
    assert_invalid_token(get_me(client, "Bearer " + ".".join(["a" * (size // 3)] * 3)))


# --- how the token is presented -------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    "template",
    [
        "{t}",
        "Bearer",
        "Bearer ",
        "Bearer  {t}",
        "Bearer {t} ",
        "Bearer {t} extra",
        "Bearer {t},{t}",
        "Bearer, {t}",
        "Bearer\t{t}",
        "Bearer{t}",
        "Basic {t}",
        "Token {t}",
        "JWT {t}",
        "Digest {t}",
        'Bearer "{t}"',
        "Bearer '{t}'",
        "Bearer Bearer {t}",
        "Bearer {t}.",
        "Bearer {t}x",
        "Bearer x{t}",
        "Bearer {tl}",
        "Bearer \x00{t}",
        "Bearer {t}\x00",
        "Bearer \xa0{t}",
    ],
    ids=repr,
)
def test_only_the_exact_bearer_form_is_accepted(signed_in, template):
    client, _, _, _, access, _ = signed_in
    sent = template.format(t=access, tl=access.lower())
    response = client.get(ME, headers=[("Authorization", sent.encode("latin-1"))])
    assert_invalid_token(response)


@pytest.mark.integration
@pytest.mark.parametrize("scheme", ["bearer", "BEARER", "BeArEr"])
def test_the_scheme_is_case_insensitive_as_documented(signed_in, scheme):
    client, _, _, _, access, _ = signed_in
    assert get_me(client, f"{scheme} {access}").status_code == 200


@pytest.mark.integration
def test_a_token_in_the_query_the_cookie_or_the_body_is_ignored(signed_in):
    client, _, _, _, access, _ = signed_in
    client.cookies.clear()
    for name in ("access_token", "accessToken", "token", "Authorization", "jwt"):
        assert_invalid_token(client.get(ME, params={name: access}))
        assert_invalid_token(client.get(ME, params={name: f"Bearer {access}"}))
    for cookie in ("accessToken", "access_token", "token", "Authorization", "refreshToken"):
        assert_invalid_token(client.get(ME, headers={"Cookie": f"{cookie}={access}"}))
        assert_invalid_token(client.get(ME, headers={"Cookie": f"{cookie}=Bearer {access}"}))
    assert_invalid_token(client.request("GET", ME, json={"accessToken": access}))
    for header in ("X-Access-Token", "X-Auth-Token", "X-Authorization", "Proxy-Authorization"):
        assert_invalid_token(client.get(ME, headers={header: f"Bearer {access}"}))


@pytest.mark.integration
def test_two_authorization_headers_never_mix_two_users(env):
    client, database, _ = env
    first = insert_user(database, email="one@example.com")
    second = insert_user(database, email="two@example.com")
    service = AccessTokenService(private_key=PRIVATE_KEY, issuer=ISSUER)
    token_one, token_two = service.issue(first).token, service.issue(second).token
    seen = set()
    for pair in (
        (f"Bearer {token_one}", f"Bearer {token_two}"),
        (f"Bearer {token_two}", f"Bearer {token_one}"),
        (f"Bearer {token_one}", "Bearer garbage"),
        ("Bearer garbage", f"Bearer {token_one}"),
    ):
        response = get_me(client, headers=[("Authorization", value) for value in pair])
        assert response.status_code in {200, 401}
        if response.status_code == 200:
            seen.add((pair, response.json()["id"]))
            # Whatever header is chosen, the answer is for one of the tokens that was sent.
            assert response.json()["id"] in {str(first), str(second)}
    # A garbage header in front can never be rescued by a good one behind it.
    garbage_first = get_me(
        client,
        headers=[("Authorization", "Bearer garbage"), ("Authorization", f"Bearer {token_one}")],
    )
    assert garbage_first.status_code == 401


@pytest.mark.integration
def test_the_refresh_token_is_not_an_access_token(signed_in):
    client, _, _, _, _, refresh_token = signed_in
    assert_invalid_token(get_me(client, f"Bearer {refresh_token}"))


# =============================================================================================
# Refresh Token
# =============================================================================================


def assert_refused_refresh(response):
    assert response.status_code == 401, response.text
    assert response.json()["code"] in {"AUTH_INVALID", "SESSION_EXPIRED"}
    assert "set-cookie" not in response.headers
    assert set(response.json()) == {"code", "message", "requestId"}


@pytest.mark.integration
def test_the_token_is_read_only_from_the_refresh_cookie(signed_in):
    client, database, _, _, _, token = signed_in
    before = rows(database)
    client.cookies.clear()
    hit = {"Origin": ORIGIN}
    attempts = [
        client.post(REFRESH, headers=hit, params={"refreshToken": token}),
        client.post(REFRESH, headers=hit, params={"refresh_token": token, "token": token}),
        client.post(REFRESH, headers=hit, json={"refreshToken": token}),
        client.post(REFRESH, headers=hit, data={"refreshToken": token}),
        client.post(REFRESH, headers={**hit, "Authorization": f"Bearer {token}"}),
        client.post(REFRESH, headers={**hit, "X-Refresh-Token": token}),
        client.post(REFRESH, headers={**hit, "Cookie": f"refresh_token={token}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"refreshtoken={token}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"RefreshToken={token}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"__Host-refreshToken={token}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"googleOAuth={token}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"refreshToken={token.upper()}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"refreshToken={token[:-1]}"}),
        client.post(REFRESH, headers={**hit, "Cookie": f"refreshToken={token}x"}),
        client.post(
            REFRESH,
            headers={**hit, "Cookie": f"refreshToken=%{token[:2].encode().hex()}{token[2:]}"},
        ),
    ]
    for response in attempts:
        assert_refused_refresh(response)
    assert rows(database) == before
    assert refresh(client, token).status_code == 200


@pytest.mark.integration
def test_the_refresh_cookie_is_scoped_by_path_in_the_browser_jar(env):
    client, database, _ = env
    insert_user(database)
    client.cookies.clear()
    assert client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD}).status_code == 200

    def cookie_sent_to(path: str) -> str | None:
        probe = urllib.request.Request("http://testserver" + path)
        client.cookies.jar.add_cookie_header(probe)
        return probe.get_header("Cookie")

    for path in (REFRESH, LOGOUT, "/api/v1/auth/google/start", "/api/v1/auth/anything/deeper"):
        assert "refreshToken=" in (cookie_sent_to(path) or ""), path
    for path in (
        ME,
        "/api/v1/authx",
        "/api/v1/auth-other",
        "/api/v1/catalog/products",
        "/api",
        "/",
    ):
        assert cookie_sent_to(path) is None, path


@pytest.mark.integration
def test_a_refresh_answers_for_the_cookie_owner_whatever_else_is_sent(env):
    client, database, _ = env
    alice = insert_user(database, email="alice@example.com")
    bob = insert_user(database, email="bob@example.com")
    alice_access, _ = login(client, "alice@example.com")
    _, bob_refresh = login(client, "bob@example.com")
    response = refresh(
        client,
        bob_refresh,
        extra={
            "Authorization": f"Bearer {alice_access}",
            "X-User-Id": str(alice),
            "X-User-Role": "ADMIN",
        },
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == str(bob)
    claims = jwt.decode(response.json()["accessToken"], options={"verify_signature": False})
    assert claims["sub"] == str(bob)


@pytest.mark.integration
def test_each_refresh_keeps_one_family_and_never_creates_a_second_live_token(signed_in):
    client, database, _, _, _, token = signed_in
    for _ in range(5):
        response = refresh(client, token)
        assert response.status_code == 200
        token = client.cookies.get("refreshToken")
    table = rows(database)
    assert len({row["family_id"] for row in table}) == 1
    assert len([row for row in table if row["revoked_at"] is None]) == 1
    assert len(table) == 6


@pytest.mark.integration
def test_the_database_itself_refuses_a_second_live_token_in_a_family(signed_in):
    _, database, _, user_id, _, _ = signed_in
    family = rows(database)[0]["family_id"]
    with pytest.raises(DBAPIError, match="uq_refresh_sessions_one_unrevoked_per_family"):
        sql(
            database,
            "INSERT INTO commerce_identity.refresh_sessions (id, user_id, family_id, token_hash,"
            " expires_at, family_expires_at) VALUES (:id, :user, :family, :hash, :idle, :fam)",
            {
                "id": uuid4(),
                "user": user_id,
                "family": family,
                "hash": "0" * 64,
                "idle": NOW + timedelta(days=1),
                "fam": NOW + timedelta(days=2),
            },
        )


@pytest.mark.integration
def test_many_simultaneous_refreshes_of_one_token_leave_nothing_alive(signed_in):
    client, database, _, _, _, token = signed_in
    client.cookies.clear()

    def attempt(_):
        return client.post(
            REFRESH, headers={"Origin": ORIGIN, "Cookie": f"refreshToken={token}"}
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(attempt, range(8)))
    assert statuses.count(200) <= 1
    assert set(statuses) <= {200, 401}
    table = rows(database)
    # Reuse was seen, so the whole family is revoked: not even the token that won is alive.
    assert [row for row in table if row["revoked_at"] is None] == []
    assert len({row["family_id"] for row in table}) == 1
    assert len(table) <= 2
    if statuses.count(200) == 1:
        winner = max(table, key=lambda row: row["created_at"])
        assert winner["replaced_by_id"] is None


@pytest.mark.integration
def test_an_old_token_replayed_after_several_rotations_kills_the_newest(signed_in):
    client, database, _, _, _, first = signed_in
    assert refresh(client, first).status_code == 200
    second = client.cookies.get("refreshToken")
    assert refresh(client, second).status_code == 200
    third = client.cookies.get("refreshToken")
    assert_refused_refresh(refresh(client, first))
    assert [row for row in rows(database) if row["revoked_at"] is None] == []
    assert_refused_refresh(refresh(client, third))
    assert_refused_refresh(refresh(client, second))
    assert get_me(client, "Bearer x").status_code == 401


@pytest.mark.integration
def test_one_users_reuse_does_not_end_another_users_sessions(env):
    client, database, _ = env
    insert_user(database, email="a@example.com")
    insert_user(database, email="b@example.com")
    _, a_token = login(client, "a@example.com")
    _, b_token = login(client, "b@example.com")
    assert refresh(client, a_token).status_code == 200
    assert_refused_refresh(refresh(client, a_token))
    assert refresh(client, b_token).status_code == 200


@pytest.mark.integration
def test_a_token_of_one_user_cannot_be_logged_out_by_another_users_request(env):
    client, database, _ = env
    insert_user(database, email="a@example.com")
    insert_user(database, email="b@example.com")
    _, a_token = login(client, "a@example.com")
    b_access, _ = login(client, "b@example.com")
    client.cookies.clear()
    # Logout names its family only by the cookie; an Access Token of someone else changes nothing.
    response = client.post(
        LOGOUT,
        headers={
            "Origin": ORIGIN,
            "Authorization": f"Bearer {b_access}",
            "Cookie": f"refreshToken={a_token}",
        },
    )
    assert response.status_code == 204
    assert_refused_refresh(refresh(client, a_token))
    other = [row for row in rows(database) if row["revoked_at"] is None]
    assert len(other) == 1


@pytest.mark.integration
def test_logout_with_garbage_never_touches_a_live_session(signed_in):
    client, database, _, _, _, token = signed_in
    before = rows(database)
    for value in (None, "", "x", token[:-1], token + "x", token.upper(), "a" * 4000):
        client.cookies.clear()
        headers = {"Origin": ORIGIN}
        if value is not None:
            headers["Cookie"] = f"refreshToken={value}"
        assert client.post(LOGOUT, headers=headers).status_code == 204
    assert rows(database) == before


@pytest.mark.integration
def test_expiry_is_judged_by_the_server_clock_not_by_the_client(signed_in):
    client, database, clock, _, _, token = signed_in
    clock.now = NOW + timedelta(days=7)
    response = refresh(
        client, token, extra={"Date": "Mon, 01 Jan 2001 00:00:00 GMT", "Expires": "0"}
    )
    assert response.status_code == 401 and response.json()["code"] == "SESSION_EXPIRED"
    assert len(rows(database)) == 1


@pytest.mark.integration
def test_a_disabled_user_loses_the_session_even_with_a_perfect_token(signed_in):
    client, database, _, _, access, token = signed_in
    sql(database, "UPDATE commerce_identity.users SET status='DISABLED'")
    assert_refused_refresh(refresh(client, token))
    assert [row for row in rows(database) if row["revoked_at"] is None] == []
    sql(database, "UPDATE commerce_identity.users SET status='ACTIVE'")
    assert_refused_refresh(refresh(client, token))
    # The old Access Token is still honest about who it is: callers read ``status`` themselves.
    sql(database, "UPDATE commerce_identity.users SET status='DISABLED'")
    assert get_me(client, f"Bearer {access}").json()["status"] == "DISABLED"


@pytest.mark.integration
def test_no_secret_is_stored_in_any_table(signed_in):
    client, database, _, _, access, token = signed_in
    second = refresh(client, token)
    assert second.status_code == 200
    new_token = client.cookies.get("refreshToken")
    dump = json.dumps(
        {
            table: [dict(row) for row in sql(database, f"SELECT * FROM commerce_identity.{table}")]
            for table in ("users", "refresh_sessions", "user_identities")
        },
        default=str,
    )
    for secret in (token, new_token, access, second.json()["accessToken"], PASSWORD):
        assert secret not in dump
    assert hashlib.sha256(new_token.encode()).hexdigest() in dump


# =============================================================================================
# A random sequence of operations against a model
# =============================================================================================


def check_invariants(database, known_tokens: set[str]) -> None:
    table = rows(database)
    by_id = {row["id"]: row for row in table}
    families: dict = {}
    for row in table:
        families.setdefault(row["family_id"], []).append(row)
        assert re.fullmatch(r"[0-9a-f]{64}", row["token_hash"])
        assert row["expires_at"] <= row["family_expires_at"]
        assert row["token_hash"] not in known_tokens
        if row["replaced_by_id"] is not None:
            assert row["revoked_at"] is not None
            target = by_id[row["replaced_by_id"]]
            assert (target["family_id"], target["user_id"]) == (row["family_id"], row["user_id"])
    for members in families.values():
        assert len([row for row in members if row["revoked_at"] is None]) <= 1
        assert len({row["user_id"] for row in members}) == 1


class Family:
    def __init__(self, user: str, token: str, now: datetime) -> None:
        self.user = user
        self.tokens = [token]
        self.alive = True
        self.idle_ends = now + timedelta(days=7)
        self.ends = now + timedelta(days=30)

    @property
    def current(self) -> str:
        return self.tokens[-1]


@pytest.mark.integration
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_random_sequence_of_session_operations_follows_the_rules(env, seed):
    client, database, clock = env
    rng = random.Random(seed)
    users = {name: insert_user(database, email=f"{name}@example.com") for name in "abc"}
    status = dict.fromkeys(users, "ACTIVE")
    families: list[Family] = []
    all_tokens: set[str] = set()

    for step in range(70):
        action = rng.choice(
            [
                "login",
                "login",
                "refresh",
                "refresh",
                "refresh",
                "stale",
                "stale",
                "logout",
                "toggle",
                "wait",
            ]
        )
        label = f"seed={seed} step={step} action={action}"
        if action == "login":
            name = rng.choice(list(users))
            client.cookies.clear()
            response = client.post(
                LOGIN, json={"email": f"{name}@example.com", "password": PASSWORD}
            )
            if status[name] == "ACTIVE":
                assert response.status_code == 200, label
                token = client.cookies.get("refreshToken")
                families.append(Family(name, token, clock.now))
                all_tokens.add(token)
            else:
                assert response.status_code == 403, label
        elif action in {"refresh", "stale"} and families:
            rotated = [f for f in families if len(f.tokens) > 1 and f.alive]
            family = rng.choice(rotated if action == "stale" and rotated else families)
            if action == "stale" and len(family.tokens) > 1:
                token = rng.choice(family.tokens[:-1])
            else:
                token = family.current
            is_current = token == family.current
            expect_ok = (
                family.alive
                and is_current
                and clock.now < family.idle_ends
                and status[family.user] == "ACTIVE"
            )
            response = refresh(client, token)
            assert response.status_code == (200 if expect_ok else 401), (label, response.text)
            if expect_ok:
                new = client.cookies.get("refreshToken")
                family.tokens.append(new)
                all_tokens.add(new)
                family.idle_ends = min(clock.now + timedelta(days=7), family.ends)
            elif family.alive and not is_current:
                family.alive = False  # reuse of a rotated-away token ends the session
                # ... including the token that was current a moment ago.
                assert refresh(client, family.current).status_code == 401, label
            elif family.alive and is_current and status[family.user] != "ACTIVE":
                family.alive = False  # a disabled user's refresh revokes the family
        elif action == "logout" and families:
            family = rng.choice(families)
            token = rng.choice(family.tokens)
            assert logout(client, token).status_code == 204, label
            family.alive = False
        elif action == "toggle":
            name = rng.choice(list(users))
            status[name] = "DISABLED" if status[name] == "ACTIVE" else "ACTIVE"
            sql(
                database,
                "UPDATE commerce_identity.users SET status = :s WHERE email = :e",
                {"s": status[name], "e": f"{name}@example.com"},
            )
        elif action == "wait":
            clock.now += timedelta(days=rng.choice([0, 1, 3, 6, 8, 20]))
        check_invariants(database, all_tokens)

    # Whatever happened, a dead family never comes back and every rotated token is dead.
    for family in families:
        for token in family.tokens[:-1]:
            assert refresh(client, token).status_code == 401
        if not family.alive:
            assert refresh(client, family.current).status_code == 401
    check_invariants(database, all_tokens)
