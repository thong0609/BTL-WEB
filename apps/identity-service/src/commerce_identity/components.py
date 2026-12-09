"""Auth building blocks created once per app, and their configuration checks."""

from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, Request

from commerce_backend_common.application import AppLifespan
from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import AccessTokenService, load_private_key
from commerce_identity.google_id_tokens import GoogleIdTokenVerifier
from commerce_identity.oauth_cookies import CookieCipher, load_cookie_key
from commerce_identity.settings import Settings

GOOGLE_HTTP_TIMEOUT_SECONDS = 5.0


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AuthComponents:
    """Each part is None when its configuration is absent; a part that is configured but
    invalid stops the service at startup instead."""

    access_tokens: AccessTokenService | None
    cookie_cipher: CookieCipher | None
    google_verifier: GoogleIdTokenVerifier | None
    refresh_cookie_secure: bool
    clock: Callable[[], datetime]
    trusted_origins: frozenset[str] = frozenset()


def auth_lifespan(config: Settings, clock: Callable[[], datetime] | None = None) -> AppLifespan:
    @asynccontextmanager
    async def resources(app: FastAPI) -> AsyncIterator[None]:
        # Built before anything is opened, so a bad key fails fast and leaks no client.
        access_tokens = None
        if config.jwt_private_key_pem is not None:
            access_tokens = AccessTokenService(
                private_key=load_private_key(config.jwt_private_key_pem.get_secret_value()),
                issuer=config.jwt_issuer,
                clock=clock or _utc_now,
            )
        cookie_cipher = None
        if config.oauth_cookie_secret is not None:
            cookie_cipher = CookieCipher(
                key=load_cookie_key(config.oauth_cookie_secret.get_secret_value()),
                clock=clock or _utc_now,
            )
        async with AsyncExitStack() as stack:
            google_verifier = None
            if config.google_client_id:
                http_client = await stack.enter_async_context(
                    httpx.AsyncClient(
                        timeout=httpx.Timeout(GOOGLE_HTTP_TIMEOUT_SECONDS),
                        follow_redirects=False,
                        trust_env=False,
                    )
                )
                google_verifier = GoogleIdTokenVerifier(
                    client_id=config.google_client_id, http_client=http_client
                )
            app.state.auth = AuthComponents(
                access_tokens=access_tokens,
                cookie_cipher=cookie_cipher,
                google_verifier=google_verifier,
                refresh_cookie_secure=config.refresh_cookie_secure,
                clock=clock or _utc_now,
                trusted_origins=frozenset(config.auth_trusted_origins),
            )
            try:
                yield
            finally:
                app.state.auth = None

    return resources


def get_auth(request: Request) -> AuthComponents:
    auth: AuthComponents | None = getattr(request.app.state, "auth", None)
    if auth is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Authentication is not available")
    return auth
