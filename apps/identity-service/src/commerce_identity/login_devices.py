"""Device cookies: wrong passwords sent by someone else cannot lock an account's owner out.

The login limit counts per email. On its own that lets anyone who knows an email send ten wrong
passwords and keep the owner out for the whole window, again and again. An IP address cannot
tell the two apart here: behind Next and the gateway every request shares one peer address, and
``X-Forwarded-For`` is whatever the client sends (IDN-24 D.3).

So a browser that has signed in to an account gets a sealed ``loginDevice`` cookie naming that
account (by the email's hash, as the counter does) and a random device id. A later login for the
same email that carries the cookie is counted under the device id instead of the shared email
counter. Whoever guesses without the cookie only fills the shared counter; the owner, on a browser
they signed in from before, keeps their own counter and can still sign in.

What this does not cover: the owner on a new browser, or after clearing cookies, still meets the
shared counter. A device id can only be obtained by signing in, so it cannot be minted for
someone else's account, and a cookie for one account is ignored for any other.
"""

import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from fastapi import Request, Response

from commerce_identity.oauth_cookies import (
    KEY_BYTES,
    CookieCipher,
    InvalidCookieError,
    load_cookie_key,
)
from commerce_identity.settings import Settings

LOGIN_DEVICE_COOKIE: Final = "loginDevice"
# Sent only with sign-in requests, never with the rest of the API.
LOGIN_DEVICE_PATH: Final = "/api/v1/auth/login"
LOGIN_DEVICE_TTL: Final = timedelta(days=180)


@dataclass(frozen=True)
class LoginDevices:
    cipher: CookieCipher
    secure: bool

    def device_for(self, request: Request, account: str) -> str | None:
        """The device id of a valid cookie sealed for ``account``, or None."""
        value = request.cookies.get(LOGIN_DEVICE_COOKIE)
        if not value:
            return None
        try:
            payload = self.cipher.unseal(LOGIN_DEVICE_COOKIE, value)
        except InvalidCookieError:
            return None
        device = payload.get("dev")
        if payload.get("sub") != account or not isinstance(device, str) or not device:
            return None
        return device

    def remember(self, response: Response, account: str, device: str | None) -> None:
        """After a sign-in: (re)issue the cookie, keeping the device id the browser had."""
        payload = {"sub": account, "dev": device or secrets.token_urlsafe(16)}
        response.set_cookie(
            LOGIN_DEVICE_COOKIE,
            self.cipher.seal(LOGIN_DEVICE_COOKIE, payload, ttl=LOGIN_DEVICE_TTL),
            max_age=int(LOGIN_DEVICE_TTL.total_seconds()),
            path=LOGIN_DEVICE_PATH,
            httponly=True,
            samesite="lax",
            secure=self.secure,
        )


def build_login_devices(settings: Settings, clock: Callable[[], datetime]) -> LoginDevices:
    """Sealed with ``OAUTH_COOKIE_SECRET`` when it is set (the cookie name keeps the values of
    different cookies apart). Without it, a key made at startup: cookies then last until the
    service restarts, after which their owners simply meet the shared counter again."""
    key = os.urandom(KEY_BYTES)
    if settings.oauth_cookie_secret is not None:
        try:
            key = load_cookie_key(settings.oauth_cookie_secret.get_secret_value())
        except ValueError:
            pass  # The auth lifespan reports a malformed secret; nothing to add here.
    return LoginDevices(
        cipher=CookieCipher(key=key, clock=clock), secure=settings.refresh_cookie_secure
    )
