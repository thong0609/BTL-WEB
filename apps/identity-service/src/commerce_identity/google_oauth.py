"""The browser-facing half of Google sign-in: PKCE values, the authorization URL, the code
exchange, and the page that reports the result (IDN-02, DEC-18).

Google only proves who the person is. This module never keeps a Google token: the ID Token
returned by the token endpoint goes straight to ``GoogleIdTokenVerifier`` and is dropped.
The endpoints are constants (values of the Google discovery document), not read at startup.
"""

import base64
import hashlib
import json
import logging
import re
import secrets
from typing import Final
from urllib.parse import urlencode, urlsplit

import httpx

logger = logging.getLogger(__name__)

GOOGLE_AUTHORIZATION_ENDPOINT: Final = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT: Final = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPE: Final = "openid email profile"

# Result vocabulary shared by the popup message and the redirect query string (HTTP-API 5A).
RESULT_SUCCESS: Final = "success"
RESULT_ERROR: Final = "error"
ACCOUNT_LINK_REQUIRED: Final = "ACCOUNT_LINK_REQUIRED"
GOOGLE_AUTH_FAILED: Final = "GOOGLE_AUTH_FAILED"
GOOGLE_EMAIL_UNVERIFIED: Final = "GOOGLE_EMAIL_UNVERIFIED"
GOOGLE_EMAIL_MISMATCH: Final = "GOOGLE_EMAIL_MISMATCH"
GOOGLE_IDENTITY_TAKEN: Final = "GOOGLE_IDENTITY_TAKEN"
GOOGLE_ALREADY_LINKED: Final = "GOOGLE_ALREADY_LINKED"

BROADCAST_CHANNEL_NAME: Final = "commerce-google-auth"
MESSAGE_TYPE: Final = "google-auth"
REDIRECT_QUERY_RESULT: Final = "google"
REDIRECT_QUERY_CODE: Final = "code"
DEFAULT_RESULT_PATH: Final = "/login"

PKCE_BYTES: Final = 32
STATE_BYTES: Final = 32
NONCE_BYTES: Final = 32
MAX_RESULT_PATH_LENGTH: Final = 200
# One "/", then path characters only: no "//", no backslash, no query or fragment (the result
# is appended as a query string), so the redirect can never leave this site.
_RESULT_PATH: Final = re.compile(r"/(?!/)[A-Za-z0-9/_.~-]*")


class GoogleExchangeRejectedError(Exception):
    """Google refused the code (expired, reused, wrong verifier or redirect URI)."""


class GoogleExchangeUnavailableError(Exception):
    """The token endpoint could not be reached or answered with a server error."""


def parse_result_path(value: str) -> str:
    """Validate ``GOOGLE_RESULT_REDIRECT_PATH``: a site-relative path, nothing else."""
    if len(value) > MAX_RESULT_PATH_LENGTH or not _RESULT_PATH.fullmatch(value):
        raise ValueError("GOOGLE_RESULT_REDIRECT_PATH must be a path like /login")
    return value


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def new_state() -> str:
    return secrets.token_urlsafe(STATE_BYTES)


def new_nonce() -> str:
    return secrets.token_urlsafe(NONCE_BYTES)


def new_code_verifier() -> str:
    """43 characters of base64url: inside the 43 to 128 that RFC 7636 allows."""
    return secrets.token_urlsafe(PKCE_BYTES)


def code_challenge(verifier: str) -> str:
    """The S256 challenge: base64url(SHA-256(verifier)) without padding."""
    return _b64url(hashlib.sha256(verifier.encode("ascii")).digest())


class GoogleOAuthClient:
    """OAuth client settings plus the one outgoing call (the code exchange).

    ``http_client`` is owned by the caller: created once at startup, closed at shutdown,
    not following redirects and not reading proxy settings from the environment.
    """

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        http_client: httpx.AsyncClient,
        authorization_endpoint: str = GOOGLE_AUTHORIZATION_ENDPOINT,
        token_endpoint: str = GOOGLE_TOKEN_ENDPOINT,
    ) -> None:
        if not client_id or not client_secret:
            raise ValueError("Google client id and secret must not be empty")
        parts = urlsplit(redirect_uri)
        if parts.scheme not in {"http", "https"} or not parts.netloc or parts.fragment:
            raise ValueError("GOOGLE_REDIRECT_URI must be an absolute http(s) URL")
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._http = http_client
        self._authorization_endpoint = authorization_endpoint
        self._token_endpoint = token_endpoint

    def authorization_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        query = urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "response_type": "code",
                "scope": GOOGLE_SCOPE,
                "state": state,
                "nonce": nonce,
                "code_challenge": code_challenge(code_verifier),
                "code_challenge_method": "S256",
            }
        )
        return f"{self._authorization_endpoint}?{query}"

    async def exchange_code(self, *, code: str, code_verifier: str) -> str:
        """Trade the authorization code for the ID Token. Nothing else is read or kept."""
        try:
            response = await self._http.post(
                self._token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._redirect_uri,
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "code_verifier": code_verifier,
                },
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise GoogleExchangeUnavailableError("Google token endpoint unreachable") from exc
        if response.status_code != 200:
            # Only the status number: the body, the code, the verifier and the client secret
            # never reach the log.
            logger.warning("Google token endpoint answered HTTP %d", response.status_code)
        if response.status_code >= 500:
            raise GoogleExchangeUnavailableError("Google token endpoint failed")
        if response.status_code != 200:
            raise GoogleExchangeRejectedError("Google refused the authorization code")
        try:
            body = response.json()
        except ValueError as exc:
            raise GoogleExchangeUnavailableError("Google token response is not JSON") from exc
        id_token = body.get("id_token") if isinstance(body, dict) else None
        if not isinstance(id_token, str) or not id_token:
            raise GoogleExchangeRejectedError("Google token response has no ID token")
        return id_token


def redirect_location(path: str, *, code: str | None) -> str:
    """Where ``display=redirect`` sends the browser: the configured path plus the result."""
    if code is None:
        return f"{path}?{REDIRECT_QUERY_RESULT}={RESULT_SUCCESS}"
    query = urlencode({REDIRECT_QUERY_RESULT: RESULT_ERROR, REDIRECT_QUERY_CODE: code})
    return f"{path}?{query}"


def _embed(value: object) -> str:
    """A JavaScript string literal that can sit inside ``<script>`` without ending it.

    ``json.dumps`` already escapes quotes, backslashes and non-ASCII text, but leaves ``<``,
    so ``</script>`` or ``<!--`` in a value would end or change the script element.
    """
    return json.dumps(value).replace("<", "\\u003c")


def popup_script(*, code: str | None) -> str:
    """The script of the popup result page. Only fixed vocabulary is embedded, never input."""
    message: dict[str, str] = {
        "type": MESSAGE_TYPE,
        "status": RESULT_SUCCESS if code is None else RESULT_ERROR,
    }
    if code is not None:
        message["code"] = code
    return (
        f"(function(){{var m={_embed(message)};"
        "try{if(window.opener){window.opener.postMessage(m,location.origin);}}catch(e){}"
        f"try{{var c=new BroadcastChannel({_embed(BROADCAST_CHANNEL_NAME)});"
        "c.postMessage(m);c.close();}catch(e){}"
        "setTimeout(function(){try{window.close();}catch(e){}},100);})();"
    )


def popup_page(*, code: str | None) -> tuple[str, str]:
    """The popup result page and the CSP that allows exactly its one script."""
    script = popup_script(code=code)
    text = (
        "Đã xong. Bạn có thể đóng cửa sổ này."
        if code is None
        else "Đăng nhập Google không thành công. Bạn có thể đóng cửa sổ này."
    )
    html = (
        '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Google</title></head><body><p>{text}</p><script>{script}</script></body></html>"
    )
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    policy = (
        f"default-src 'none'; script-src 'sha256-{digest}'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    )
    return html, policy
