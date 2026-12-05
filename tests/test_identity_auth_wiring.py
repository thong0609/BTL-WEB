"""Auth components are built at startup from settings, without a database."""

import base64
import os
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr

from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import AccessTokenService
from commerce_identity.components import get_auth
from commerce_identity.main import create_app
from commerce_identity.settings import Settings


def pem_of(key_size: int = 2048) -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=key_size)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


PEM = pem_of()
COOKIE_SECRET = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_nothing_is_configured_by_default():
    app = create_app(settings())
    with TestClient(app) as client:
        auth = app.state.auth
        assert auth.access_tokens is None
        assert auth.cookie_cipher is None
        assert auth.google_verifier is None
        assert auth.google_client is None
        assert auth.google_result_path == "/login"
        assert auth.refresh_cookie_secure is False
        assert auth.trusted_origins == frozenset()
        assert client.get("/health/live").status_code == 200


def test_state_is_cleared_after_shutdown():
    app = create_app(settings(jwt_private_key_pem=SecretStr(PEM)))
    with TestClient(app):
        assert app.state.auth is not None
    assert app.state.auth is None


def test_signing_key_builds_a_working_token_service():
    app = create_app(settings(jwt_private_key_pem=SecretStr(PEM), jwt_issuer="issuer-under-test"))
    with TestClient(app):
        service = app.state.auth.access_tokens
        assert len(service.key_id) == 43
        token = service.issue(uuid4())
        payload = jwt.decode(token.token, options={"verify_signature": False})
        assert payload["iss"] == "issuer-under-test"
        assert service.verify(token.token).user_id is not None


def test_signing_key_written_on_one_line_with_escaped_newlines_is_accepted():
    one_line = PEM.replace("\n", "\\n")
    assert "\n" not in one_line
    app = create_app(settings(jwt_private_key_pem=SecretStr(one_line)))
    with TestClient(app):
        assert isinstance(app.state.auth.access_tokens, AccessTokenService)


@pytest.mark.parametrize(
    "value",
    [
        "not a pem",
        "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n",
        "   ",
    ],
)
def test_invalid_signing_key_stops_the_service_without_leaking_it(value):
    app = create_app(settings(jwt_private_key_pem=SecretStr(value)))
    with pytest.raises(ValueError) as caught, TestClient(app):
        pass
    assert not value.strip() or value.strip() not in str(caught.value)


def test_weak_signing_key_stops_the_service():
    app = create_app(settings(jwt_private_key_pem=SecretStr(pem_of(1024))))
    with pytest.raises(ValueError), TestClient(app):
        pass


def test_encrypted_signing_key_is_rejected():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    encrypted = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(b"passphrase"),
    ).decode()
    app = create_app(settings(jwt_private_key_pem=SecretStr(encrypted)))
    with pytest.raises(ValueError), TestClient(app):
        pass


def test_cookie_secret_builds_a_working_cipher():
    app = create_app(settings(oauth_cookie_secret=SecretStr(COOKIE_SECRET)))
    with TestClient(app):
        cipher = app.state.auth.cookie_cipher
        sealed = cipher.seal("googleOAuth", {"state": "s"}, ttl=timedelta(minutes=5))
        assert cipher.unseal("googleOAuth", sealed)["state"] == "s"


@pytest.mark.parametrize("secret", ["short", "a" * 44, "!" * 43, ""])
def test_invalid_cookie_secret_stops_the_service_without_leaking_it(secret):
    app = create_app(settings(oauth_cookie_secret=SecretStr(secret)))
    with pytest.raises(ValueError) as caught, TestClient(app):
        pass
    assert secret == "" or secret not in str(caught.value)


def test_one_bad_secret_stops_the_service_even_when_the_other_is_fine():
    app = create_app(
        settings(jwt_private_key_pem=SecretStr(PEM), oauth_cookie_secret=SecretStr("short"))
    )
    with pytest.raises(ValueError), TestClient(app):
        pass


def test_google_client_id_creates_a_verifier():
    app = create_app(settings(google_client_id="client-id.apps.googleusercontent.com"))
    with TestClient(app):
        assert app.state.auth.google_verifier is not None


def test_cookie_secure_flag_is_passed_through():
    app = create_app(settings(refresh_cookie_secure=True))
    with TestClient(app):
        assert app.state.auth.refresh_cookie_secure is True


def test_login_is_unavailable_without_a_database_and_without_a_key():
    app = create_app(settings())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login", json={"email": "user@example.com", "password": "x"}
        )
    assert response.status_code == 503
    assert "set-cookie" not in response.headers


def test_google_http_client_never_follows_redirects_or_reads_proxy_env():
    app = create_app(settings(google_client_id="client-id.apps.googleusercontent.com"))
    with TestClient(app):
        client = app.state.auth.google_verifier._http
        assert client.follow_redirects is False
        assert client.trust_env is False


def test_get_auth_is_unavailable_when_startup_did_not_run():
    from types import SimpleNamespace

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))
    with pytest.raises(ServiceError) as caught:
        get_auth(request)  # type: ignore[arg-type]
    assert (caught.value.status, caught.value.code) == (503, "DEPENDENCY_UNAVAILABLE")


def test_trusted_origins_from_settings_reach_the_components():
    app = create_app(
        settings(auth_trusted_origins="http://localhost:3100, https://Shop.example.com")
    )
    with TestClient(app):
        assert app.state.auth.trusted_origins == frozenset(
            {"http://localhost:3100", "https://shop.example.com"}
        )


GOOGLE = {
    "google_client_id": "client-id.apps.googleusercontent.com",
    "google_client_secret": SecretStr("client-secret"),
    "google_redirect_uri": "http://localhost:3100/api/v1/auth/google/callback",
}


@pytest.mark.parametrize("missing", list(GOOGLE))
def test_google_client_needs_id_secret_and_redirect_uri(missing):
    values = {key: value for key, value in GOOGLE.items() if key != missing}
    app = create_app(settings(**values))
    with TestClient(app):
        assert app.state.auth.google_client is None


def test_google_client_is_built_when_fully_configured():
    app = create_app(settings(**GOOGLE, google_result_redirect_path="/auth/done"))
    with TestClient(app):
        assert app.state.auth.google_client is not None
        assert app.state.auth.google_verifier is not None
        assert app.state.auth.google_result_path == "/auth/done"


def test_google_client_shares_the_hardened_http_client():
    app = create_app(settings(**GOOGLE))
    with TestClient(app):
        client = app.state.auth.google_client._http
        assert client is app.state.auth.google_verifier._http
        assert client.follow_redirects is False
        assert client.trust_env is False


def test_client_id_without_secret_still_gives_a_verifier_but_no_client():
    app = create_app(settings(google_client_id=GOOGLE["google_client_id"]))
    with TestClient(app):
        assert app.state.auth.google_verifier is not None
        assert app.state.auth.google_client is None
