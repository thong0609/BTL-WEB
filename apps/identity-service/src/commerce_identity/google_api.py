"""Google sign-in routes (mounted under /api/v1/auth/google). See HTTP-API.md section 5A.

``start`` and ``callback`` are browser navigations, so their outcome is a page or a redirect,
not the JSON error envelope. They are protected by ``state`` and PKCE, not by the Origin check
(``link/begin`` is a POST and does get it).
"""

import hmac
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import AccessTokenService, InvalidAccessTokenError
from commerce_identity.api import (
    AuthDep,
    SessionDep,
    _check_origin,
    _require_signing,
    _set_refresh_cookie,
)
from commerce_identity.components import AuthComponents, get_rate_limits
from commerce_identity.google_id_tokens import (
    GoogleEmailUnverifiedError,
    GoogleIdentity,
    GoogleIdTokenError,
    GoogleKeysUnavailableError,
)
from commerce_identity.google_oauth import (
    GOOGLE_AUTH_FAILED,
    GOOGLE_EMAIL_UNVERIFIED,
    GoogleExchangeRejectedError,
    GoogleExchangeUnavailableError,
    GoogleOAuthClient,
    new_code_verifier,
    new_nonce,
    new_state,
    popup_page,
    redirect_location,
)
from commerce_identity.google_service import begin_google_link, link_google, sign_in_with_google
from commerce_identity.oauth_cookies import (
    LINK_TICKET_COOKIE_NAME,
    LINK_TICKET_TTL,
    OAUTH_COOKIE_NAME,
    OAUTH_COOKIE_TTL,
    CookieCipher,
    InvalidCookieError,
)
from commerce_identity.rate_limit import (
    RateLimits,
    counts_reauth_failed,
    rate_limited,
    user_key,
)
from commerce_identity.schemas import LinkBeginRequest

logger = logging.getLogger(__name__)

GOOGLE_COOKIE_PATH = "/api/v1/auth/google"

google_router = APIRouter(prefix="/api/v1/auth/google", tags=["auth"])


@dataclass(frozen=True)
class _OAuthState:
    state: str
    nonce: str
    code_verifier: str
    intent: Literal["login", "link"]
    display: Literal["popup", "redirect"]
    user_id: UUID | None


def _require_google(auth: AuthComponents) -> tuple[GoogleOAuthClient, CookieCipher]:
    if auth.google_client is None or auth.cookie_cipher is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Google sign-in is not available")
    return auth.google_client, auth.cookie_cipher


def _set_google_cookie(
    response: Response, auth: AuthComponents, *, name: str, value: str, ttl: timedelta
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=int(ttl.total_seconds()),
        path=GOOGLE_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=auth.refresh_cookie_secure,
    )


def _delete_google_cookie(response: Response, auth: AuthComponents, name: str) -> None:
    response.delete_cookie(
        name,
        path=GOOGLE_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=auth.refresh_cookie_secure,
    )


def _ticket_user(cipher: CookieCipher, value: str | None) -> UUID | None:
    """The user a link ticket was issued to, or None when it is missing, forged or expired."""
    if value is None:
        return None
    try:
        payload = cipher.unseal(LINK_TICKET_COOKIE_NAME, value)
        user_id = payload.get("uid")
        return UUID(user_id) if isinstance(user_id, str) else None
    except (InvalidCookieError, ValueError):
        return None


def _oauth_state(cipher: CookieCipher, value: str | None) -> _OAuthState | None:
    if value is None:
        return None
    try:
        payload = cipher.unseal(OAUTH_COOKIE_NAME, value)
    except InvalidCookieError:
        return None
    state, nonce, verifier = payload.get("state"), payload.get("nonce"), payload.get("verifier")
    intent, display, uid = payload.get("intent"), payload.get("display"), payload.get("uid")
    if not (isinstance(state, str) and isinstance(nonce, str) and isinstance(verifier, str)):
        return None
    if intent not in {"login", "link"} or display not in {"popup", "redirect"}:
        return None
    user_id: UUID | None = None
    if intent == "link":
        try:
            user_id = UUID(uid) if isinstance(uid, str) else None
        except ValueError:
            return None
        if user_id is None:
            return None
    return _OAuthState(state, nonce, verifier, intent, display, user_id)


@google_router.get("/start")
async def start(
    auth: AuthDep,
    intent: Literal["login", "link"] = "login",
    display: Literal["popup", "redirect"] = "popup",
    link_ticket: Annotated[str | None, Cookie(alias=LINK_TICKET_COOKIE_NAME)] = None,
) -> Response:
    client, cipher = _require_google(auth)
    user_id: UUID | None = None
    if intent == "link":
        user_id = _ticket_user(cipher, link_ticket)
        if user_id is None:
            raise ServiceError(400, "VALIDATION_ERROR", "A valid link ticket is required")
    state, nonce, verifier = new_state(), new_nonce(), new_code_verifier()
    payload = {
        "state": state,
        "nonce": nonce,
        "verifier": verifier,
        "intent": intent,
        "display": display,
    }
    if user_id is not None:
        payload["uid"] = str(user_id)
    response = RedirectResponse(
        client.authorization_url(state=state, nonce=nonce, code_verifier=verifier),
        status_code=302,
    )
    _set_google_cookie(
        response,
        auth,
        name=OAUTH_COOKIE_NAME,
        value=cipher.seal(OAUTH_COOKIE_NAME, payload, ttl=OAUTH_COOKIE_TTL),
        ttl=OAUTH_COOKIE_TTL,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


async def _verified_identity(
    client: GoogleOAuthClient, auth: AuthComponents, *, code: str, flow: _OAuthState
) -> GoogleIdentity | str:
    """The verified Google identity, or the error code to report.

    A dependency failure (Google unreachable, keys unavailable) is reported with the same
    generic code as a bad token: the person can only start again either way.
    """
    verifier = auth.google_verifier
    if verifier is None:
        return GOOGLE_AUTH_FAILED
    try:
        id_token = await client.exchange_code(code=code, code_verifier=flow.code_verifier)
        return await verifier.verify(id_token, expected_nonce=flow.nonce)
    except GoogleEmailUnverifiedError:
        return GOOGLE_EMAIL_UNVERIFIED
    except GoogleIdTokenError:
        return GOOGLE_AUTH_FAILED
    except GoogleExchangeRejectedError:
        return GOOGLE_AUTH_FAILED
    except (GoogleExchangeUnavailableError, GoogleKeysUnavailableError) as error:
        logger.warning("Google sign-in dependency failure: %s", type(error).__name__)
        return GOOGLE_AUTH_FAILED


@google_router.get("/callback")
async def callback(
    session: SessionDep,
    auth: AuthDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_cookie: Annotated[str | None, Cookie(alias=OAUTH_COOKIE_NAME)] = None,
    link_ticket: Annotated[str | None, Cookie(alias=LINK_TICKET_COOKIE_NAME)] = None,
    user_agent: Annotated[str | None, Header()] = None,
) -> Response:
    client, cipher = _require_google(auth)
    flow = _oauth_state(cipher, oauth_cookie)
    outcome = await _complete(
        session,
        client,
        auth,
        cipher,
        flow=flow,
        code=code,
        state=state,
        error=error,
        link_ticket=link_ticket,
        user_agent=user_agent,
    )
    error_code, refresh = outcome
    display = flow.display if flow is not None else "popup"
    response: Response
    if display == "redirect":
        response = RedirectResponse(
            redirect_location(auth.google_result_path, code=error_code), status_code=302
        )
    else:
        html, policy = popup_page(code=error_code)
        response = HTMLResponse(html)
        response.headers["Content-Security-Policy"] = policy
        response.headers["X-Content-Type-Options"] = "nosniff"
    if refresh is not None:
        token, expires_at = refresh
        _set_refresh_cookie(response, auth, token=token, expires_at=expires_at)
    _delete_google_cookie(response, auth, OAUTH_COOKIE_NAME)
    _delete_google_cookie(response, auth, LINK_TICKET_COOKIE_NAME)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def _complete(
    session: AsyncSession,
    client: GoogleOAuthClient,
    auth: AuthComponents,
    cipher: CookieCipher,
    *,
    flow: _OAuthState | None,
    code: str | None,
    state: str | None,
    error: str | None,
    link_ticket: str | None,
    user_agent: str | None,
) -> tuple[str | None, tuple[str, datetime] | None]:
    """Run the callback checks in order, cheapest first. Returns (error code, session)."""
    failed = (GOOGLE_AUTH_FAILED, None)
    if flow is None or error is not None or not code or not state:
        return failed
    if not hmac.compare_digest(state.encode("utf-8"), flow.state.encode("utf-8")):
        return failed
    if flow.intent == "link" and _ticket_user(cipher, link_ticket) != flow.user_id:
        return failed
    found = await _verified_identity(client, auth, code=code, flow=flow)
    if isinstance(found, str):
        return found, None
    if flow.intent == "link" and flow.user_id is not None:
        result = await link_google(session, identity=found, user_id=flow.user_id)
    else:
        result = await sign_in_with_google(
            session, identity=found, user_agent=user_agent, clock=auth.clock
        )
    if result.error is not None:
        return result.error, None
    if result.refresh_token is not None and result.refresh_expires_at is not None:
        return None, (result.refresh_token, result.refresh_expires_at)
    return None, None


@google_router.post("/link/begin", status_code=204, dependencies=[Depends(_check_origin)])
async def link_begin(
    body: LinkBeginRequest,
    session: SessionDep,
    auth: AuthDep,
    limits: Annotated[RateLimits, Depends(get_rate_limits)],
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    access_tokens = _require_signing(auth)
    cipher = auth.cookie_cipher
    if cipher is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Google sign-in is not available")
    subject = _verified_subject(authorization, access_tokens)
    if subject is None:
        # No valid token, so no key to count against: the call fails with 401 as before.
        user = await begin_google_link(
            session,
            authorization=authorization,
            password=body.password,
            access_tokens=access_tokens,
        )
    else:
        # Only a wrong password (403 REAUTH_FAILED) counts; a disabled account or a user that
        # no longer exists does not, and a correct password clears the counter.
        async with rate_limited(
            limits.store,
            limits.link_begin,
            user_key(subject),
            counts=counts_reauth_failed,
            reset_on_success=True,
        ):
            user = await begin_google_link(
                session,
                authorization=authorization,
                password=body.password,
                access_tokens=access_tokens,
            )
    response = Response(status_code=204)
    _set_google_cookie(
        response,
        auth,
        name=LINK_TICKET_COOKIE_NAME,
        value=cipher.seal(LINK_TICKET_COOKIE_NAME, {"uid": str(user.id)}, ttl=LINK_TICKET_TTL),
        ttl=LINK_TICKET_TTL,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _verified_subject(authorization: str | None, access_tokens: AccessTokenService) -> UUID | None:
    """The user id inside a valid Bearer token, or None. Same parsing as ``get_current_user``."""
    scheme, _, credentials = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not credentials:
        return None
    try:
        return access_tokens.verify(credentials).user_id
    except InvalidAccessTokenError:
        return None
