"""PKCE values, authorization URL, code exchange and result pages (no database)."""

import asyncio
import base64
import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from commerce_identity.google_oauth import (
    GOOGLE_AUTHORIZATION_ENDPOINT,
    GOOGLE_TOKEN_ENDPOINT,
    GoogleExchangeRejectedError,
    GoogleExchangeUnavailableError,
    GoogleOAuthClient,
    code_challenge,
    new_code_verifier,
    new_nonce,
    new_state,
    parse_result_path,
    popup_page,
    popup_script,
    redirect_location,
)

CLIENT_ID = "client-id.apps.googleusercontent.com"
CLIENT_SECRET = "client-secret-value"
REDIRECT_URI = "http://localhost:3100/api/v1/auth/google/callback"


def make_client(handler) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def exchange(handler, **kwargs):
    client = make_client(handler)
    return asyncio.run(
        client.exchange_code(code="the-code", code_verifier="the-verifier", **kwargs)
    )


def test_code_challenge_matches_the_rfc_7636_example():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_random_values_are_long_unique_and_url_safe():
    for make in (new_state, new_nonce, new_code_verifier):
        values = {make() for _ in range(50)}
        assert len(values) == 50
        assert all(re.fullmatch(r"[A-Za-z0-9_-]{43}", value) for value in values)


def test_authorization_url_carries_every_required_parameter():
    client = make_client(lambda request: httpx.Response(500))
    url = client.authorization_url(state="the-state", nonce="the-nonce", code_verifier="verifier")
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == GOOGLE_AUTHORIZATION_ENDPOINT
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}
    assert query == {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": "the-state",
        "nonce": "the-nonce",
        "code_challenge": code_challenge("verifier"),
        "code_challenge_method": "S256",
    }
    assert "verifier" not in url.replace("code_challenge", "")
    assert CLIENT_SECRET not in url


@pytest.mark.parametrize(
    "redirect_uri", ["", "localhost:3100/cb", "ftp://localhost/cb", "/api/cb", "http://x/cb#frag"]
)
def test_redirect_uri_must_be_an_absolute_http_url(redirect_uri):
    with pytest.raises(ValueError):
        GoogleOAuthClient(
            client_id=CLIENT_ID,
            client_secret=CLIENT_SECRET,
            redirect_uri=redirect_uri,
            http_client=httpx.AsyncClient(),
        )


@pytest.mark.parametrize(("client_id", "secret"), [("", "s"), ("c", "")])
def test_client_id_and_secret_must_not_be_empty(client_id, secret):
    with pytest.raises(ValueError):
        GoogleOAuthClient(
            client_id=client_id,
            client_secret=secret,
            redirect_uri=REDIRECT_URI,
            http_client=httpx.AsyncClient(),
        )


def test_exchange_posts_the_form_to_the_token_endpoint_and_returns_the_id_token():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"id_token": "the.id.token", "access_token": "ignored"})

    assert exchange(handler) == "the.id.token"
    (request,) = seen
    assert request.method == "POST"
    assert str(request.url) == GOOGLE_TOKEN_ENDPOINT
    assert request.headers["content-type"] == "application/x-www-form-urlencoded"
    form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
    assert form == {
        "grant_type": "authorization_code",
        "code": "the-code",
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code_verifier": "the-verifier",
    }
    assert CLIENT_SECRET not in str(request.url)


@pytest.mark.parametrize("status", [400, 401, 403])
def test_exchange_rejection_is_not_a_dependency_failure(status):
    with pytest.raises(GoogleExchangeRejectedError):
        exchange(lambda request: httpx.Response(status, json={"error": "invalid_grant"}))


@pytest.mark.parametrize("body", [{}, {"id_token": ""}, {"id_token": 5}, [], "text"])
def test_exchange_without_an_id_token_is_rejected(body):
    with pytest.raises(GoogleExchangeRejectedError):
        exchange(lambda request: httpx.Response(200, json=body))


@pytest.mark.parametrize("status", [500, 502, 503])
def test_exchange_server_errors_are_a_dependency_failure(status):
    with pytest.raises(GoogleExchangeUnavailableError):
        exchange(lambda request: httpx.Response(status))


def test_exchange_network_errors_and_non_json_are_a_dependency_failure():
    def broken(request):
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(GoogleExchangeUnavailableError):
        exchange(broken)
    with pytest.raises(GoogleExchangeUnavailableError):
        exchange(lambda request: httpx.Response(200, content=b"<html>"))


def test_errors_never_contain_the_secret_or_the_code():
    with pytest.raises(GoogleExchangeRejectedError) as caught:
        exchange(lambda request: httpx.Response(400, json={"error": "invalid_grant"}))
    assert CLIENT_SECRET not in repr(caught.value)
    assert "the-code" not in repr(caught.value)


@pytest.mark.parametrize("path", ["/login", "/", "/account", "/auth/google-result", "/a_b.c~d-e"])
def test_result_path_accepts_site_relative_paths(path):
    assert parse_result_path(path) == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "login",
        "//evil.com",
        "/\\evil.com",
        "https://evil.com/login",
        "/login?next=/x",
        "/login?",
        "/a?b",
        "/login#frag",
        "/a b",
        "/login\n",
        "/" + "a" * 200,
        "/trá",
    ],
)
def test_result_path_rejects_anything_that_could_leave_the_site(path):
    with pytest.raises(ValueError):
        parse_result_path(path)


def test_redirect_location_reports_success_and_errors_in_the_query_string():
    assert redirect_location("/login", code=None) == "/login?google=success"
    assert (
        redirect_location("/login", code="ACCOUNT_LINK_REQUIRED")
        == "/login?google=error&code=ACCOUNT_LINK_REQUIRED"
    )


def message_of(script):
    return json.loads(re.search(r"var m=(\{.*?\});", script).group(1))


def test_popup_script_sends_a_token_free_message_on_both_channels():
    script = popup_script(code=None)
    assert message_of(script) == {"type": "google-auth", "status": "success"}
    assert "window.opener.postMessage(m,location.origin)" in script
    assert 'new BroadcastChannel("commerce-google-auth")' in script
    assert message_of(popup_script(code="GOOGLE_AUTH_FAILED")) == {
        "type": "google-auth",
        "status": "error",
        "code": "GOOGLE_AUTH_FAILED",
    }


def test_popup_page_policy_allows_exactly_its_own_script():
    html, policy = popup_page(code=None)
    script = re.search(r"<script>(.*)</script>", html).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in policy
    assert "default-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe-inline" not in policy
    assert html.startswith("<!doctype html>")


def test_popup_page_differs_between_success_and_error():
    ok, ok_policy = popup_page(code=None)
    bad, bad_policy = popup_page(code="GOOGLE_EMAIL_MISMATCH")
    assert ok != bad
    assert ok_policy != bad_policy
    assert "GOOGLE_EMAIL_MISMATCH" in bad
    assert "GOOGLE_EMAIL_MISMATCH" not in ok
