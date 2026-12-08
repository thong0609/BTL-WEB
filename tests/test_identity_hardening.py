# ruff: noqa: F811
"""Small hardening: popup script escaping, strict ``sub``, no proxy headers, token-endpoint log."""

import asyncio
import base64
import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from uvicorn.config import Config
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from commerce_identity import __main__ as entry
from commerce_identity.access_tokens import AccessTokenService, InvalidAccessTokenError
from commerce_identity.google_oauth import (
    GoogleExchangeRejectedError,
    GoogleExchangeUnavailableError,
    GoogleOAuthClient,
    popup_page,
    popup_script,
)
from commerce_identity.settings import Settings

# ---------------------------------------------------------------------------------------------
# BE-5 (a): the popup script
# ---------------------------------------------------------------------------------------------

HOSTILE = [
    "</script><script>alert(1)</script>",
    "</SCRIPT >",
    "<!--",
    "<script>",
    "a<b",
    '"</script>',
    "\u2028\u2029",
    "\\</script>",
]


@pytest.mark.parametrize("code", HOSTILE)
def test_popup_script_never_contains_a_raw_angle_bracket(code):
    script = popup_script(code=code)
    assert "<" not in script


@pytest.mark.parametrize("code", HOSTILE)
def test_popup_script_still_carries_the_value_unchanged(code):
    script = popup_script(code=code)
    literal = re.search(r"var m=(\{.*?\});try", script).group(1)
    assert json.loads(literal) == {"type": "google-auth", "status": "error", "code": code}


@pytest.mark.parametrize("code", [None, "GOOGLE_AUTH_FAILED", *HOSTILE])
def test_popup_page_has_one_script_and_the_policy_hash_matches_it(code):
    html, policy = popup_page(code=code)
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 1
    assert html.count("<script") == 1 and html.count("</script") == 1
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in policy
    assert scripts[0] == popup_script(code=code)


def test_the_normal_messages_are_unchanged_by_the_escaping():
    ok = popup_script(code=None)
    assert '{"type": "google-auth", "status": "success"}' in ok
    err = popup_script(code="GOOGLE_AUTH_FAILED")
    assert '"code": "GOOGLE_AUTH_FAILED"' in err
    assert 'new BroadcastChannel("commerce-google-auth")' in err


# ---------------------------------------------------------------------------------------------
# BE-5 (b): ``sub`` must be a canonical UUID
# ---------------------------------------------------------------------------------------------

ISSUER = "commerce-identity-hardening"
USER_ID = UUID("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b")
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
SERVICE = AccessTokenService(private_key=KEY, issuer=ISSUER)


def signed(sub) -> str:
    now = datetime.now(UTC).replace(microsecond=0)
    claims = {
        "iss": ISSUER,
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": SERVICE.key_id})


def test_a_canonical_sub_is_accepted():
    assert SERVICE.verify(signed(str(USER_ID))).user_id == USER_ID
    assert SERVICE.verify(signed(str(uuid4()))).user_id is not None


NON_CANONICAL = {
    "upper-case": str(USER_ID).upper(),
    "braces": "{" + str(USER_ID) + "}",
    "urn": "urn:uuid:" + str(USER_ID),
    "no-hyphens": USER_ID.hex,
    "leading-space": " " + str(USER_ID),
    "trailing-space": str(USER_ID) + " ",
    "trailing-newline": str(USER_ID) + "\n",
    "extra-hyphens": "3f2b8c1e-5d4a-4e6f-9a7b-1c2d-3e4f5a6b",
    "garbage": "' OR '1'='1",
    "empty": "",
}


@pytest.mark.parametrize("name", sorted(NON_CANONICAL))
def test_a_loosely_written_sub_is_refused(name):
    with pytest.raises(InvalidAccessTokenError):
        SERVICE.verify(signed(NON_CANONICAL[name]))


# The same through HTTP: needs the isolated database (``--run-postgres``), like the other
# endpoint tests. The helpers come from the existing auth API test module.
from fastapi.testclient import TestClient  # noqa: E402
from test_identity_auth_api import (  # noqa: E402, F401
    ISSUER as API_ISSUER,
)
from test_identity_auth_api import (  # noqa: E402, F401
    PRIVATE_KEY as API_KEY,
)
from test_identity_auth_api import (  # noqa: E402, F401
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity.main import create_app  # noqa: E402

ME = "/api/v1/users/me"
IDENTITIES = "/api/v1/users/me/identities"


def _api_token(sub: str, kid: str) -> str:
    now = int(datetime.now(UTC).timestamp())
    claims = {"iss": API_ISSUER, "sub": sub, "iat": now, "exp": now + 300}
    return jwt.encode(claims, API_KEY, algorithm="RS256", headers={"kid": kid})


@pytest.mark.integration
@pytest.mark.parametrize("path", [ME, IDENTITIES])
def test_endpoints_refuse_a_loose_sub_and_accept_the_canonical_one(identity_database, path):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    user_id = insert_user(identity_database)
    with TestClient(create_app(make_settings(identity_database))) as client:
        kid = AccessTokenService(private_key=API_KEY, issuer=API_ISSUER).key_id
        for sub in (str(user_id).upper(), user_id.hex, "{" + str(user_id) + "}"):
            response = client.get(path, headers={"Authorization": f"Bearer {_api_token(sub, kid)}"})
            assert response.status_code == 401, (sub, response.text)
            assert response.json()["code"] == "AUTH_INVALID"
            assert set(response.json()) == {"code", "message", "requestId"}
        control = client.get(
            path, headers={"Authorization": f"Bearer {_api_token(str(user_id), kid)}"}
        )
        assert control.status_code == 200, control.text


# ---------------------------------------------------------------------------------------------
# BE-3: uvicorn does not trust X-Forwarded-*
# ---------------------------------------------------------------------------------------------


def _serve_kwargs(monkeypatch) -> dict:
    monkeypatch.setenv("APP_ENV", "test")
    captured: list[dict] = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr(entry, "Settings", lambda: Settings(_env_file=None))
    entry.serve()
    assert len(captured) == 1
    return captured[0]


def test_serve_turns_proxy_headers_off(monkeypatch):
    assert _serve_kwargs(monkeypatch)["proxy_headers"] is False


async def _peer_seen_by(config: Config) -> tuple:
    seen: list[dict] = []

    async def app(scope, receive, send):
        seen.append(scope)

    config.app = app
    config.factory = False
    config.load()
    scope = {
        "type": "http",
        "scheme": "http",
        "client": ("127.0.0.1", 5000),
        "headers": [(b"x-forwarded-for", b"203.0.113.9"), (b"x-forwarded-proto", b"https")],
    }
    await config.loaded_app(scope, None, None)
    return seen[0]["client"], seen[0]["scheme"], type(config.loaded_app)


def test_with_the_served_options_a_loopback_peer_cannot_claim_another_address(monkeypatch):
    options = _serve_kwargs(monkeypatch)
    options.pop("factory")
    options["app"] = "unused"
    client, scheme, wrapper = asyncio.run(_peer_seen_by(Config(**options, lifespan="off")))
    assert client == ("127.0.0.1", 5000)
    assert scheme == "http"
    assert wrapper is not ProxyHeadersMiddleware


def test_control_uvicorn_default_does_trust_a_loopback_peer():
    """The experiment of design note 2.7: without the option the address is spoofable."""
    client, scheme, wrapper = asyncio.run(
        _peer_seen_by(Config(app="unused", lifespan="off", proxy_headers=True))
    )
    assert client[0] == "203.0.113.9"
    assert scheme == "https"
    assert wrapper is ProxyHeadersMiddleware


# ---------------------------------------------------------------------------------------------
# BE-2: the token endpoint refusal is logged by number only
# ---------------------------------------------------------------------------------------------

CLIENT_SECRET = "very-secret-client-value"
CODE = "4/the-authorization-code"
VERIFIER = "the-pkce-verifier-value"
BODY_TEXT = "invalid_grant leaked-body-marker"
REDIRECT = "http://localhost:3100/api/v1/auth/google/callback"
LOGGER = "commerce_identity.google_oauth"


def _exchange(status: int, body: object = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if body is None:
            return httpx.Response(status, text=BODY_TEXT)
        return httpx.Response(status, json=body)

    client = GoogleOAuthClient(
        client_id="client-id",
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    return asyncio.run(client.exchange_code(code=CODE, code_verifier=VERIFIER))


def _assert_nothing_sensitive(caplog):
    text = caplog.text + " ".join(str(r.args) + r.getMessage() for r in caplog.records)
    for secret in (CLIENT_SECRET, CODE, VERIFIER, BODY_TEXT, "leaked-body-marker", "invalid_grant"):
        assert secret not in text


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429])
def test_a_refusal_logs_a_warning_with_the_http_status_only(status, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(GoogleExchangeRejectedError):
        _exchange(status, {"error": "invalid_grant", "error_description": BODY_TEXT})
    records = [r for r in caplog.records if r.name == LOGGER]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert str(status) in records[0].getMessage()
    _assert_nothing_sensitive(caplog)


@pytest.mark.parametrize("status", [500, 502, 503])
def test_a_server_failure_logs_the_status_and_stays_unavailable(status, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(GoogleExchangeUnavailableError):
        _exchange(status)
    records = [r for r in caplog.records if r.name == LOGGER]
    assert [r.levelno for r in records] == [logging.WARNING]
    assert str(status) in records[0].getMessage()
    _assert_nothing_sensitive(caplog)


def test_a_good_answer_logs_nothing(caplog):
    caplog.set_level(logging.DEBUG)
    assert _exchange(200, {"id_token": "an.id.token"}) == "an.id.token"
    assert [r for r in caplog.records if r.name == LOGGER] == []
    _assert_nothing_sensitive(caplog)


def test_a_200_without_an_id_token_is_still_rejected_and_not_logged_as_http(caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(GoogleExchangeRejectedError):
        _exchange(200, {"access_token": "x"})
    assert [r for r in caplog.records if r.name == LOGGER] == []
