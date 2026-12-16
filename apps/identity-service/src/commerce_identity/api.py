"""Public authentication routes (mounted under /api/v1)."""

from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.access_tokens import AccessTokenService
from commerce_identity.addresses import (
    Address,
    AddressInput,
    AddressList,
    AddressPatch,
    add_address,
    delete_address,
    list_addresses,
    update_address,
)
from commerce_identity.auth_service import (
    LoginResult,
    UserView,
    get_current_user,
    login_user,
    logout_session,
    record_privacy_consent,
    refresh_session,
    register_user,
)
from commerce_identity.components import AuthComponents, get_auth, get_rate_limits
from commerce_identity.db import session_dependency
from commerce_identity.email_verification import (
    issue_verification,
    mark_verified,
    verify_email,
)
from commerce_identity.google_service import list_identities
from commerce_identity.origins import require_trusted_origin
from commerce_identity.password_reset import request_password_reset, reset_password
from commerce_identity.rate_limit import (
    RateLimits,
    counts_always,
    counts_invalid_credentials,
    email_key,
    rate_limited,
)
from commerce_identity.reset_mail import ResetMailer
from commerce_identity.schemas import (
    ForgotPasswordRequest,
    IdentitiesResponse,
    IdentityResponse,
    LoginRequest,
    MarkVerifiedRequest,
    PrivacyConsentRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from commerce_identity.verify_mail import VerifyMailer

REFRESH_COOKIE_NAME = "refreshToken"
REFRESH_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/v1/users", tags=["users"])
admin_router = APIRouter(prefix="/api/v1/admin/users", tags=["admin"])

SessionDep = Annotated[AsyncSession, Depends(session_dependency)]
AuthDep = Annotated[AuthComponents, Depends(get_auth)]
LimitsDep = Annotated[RateLimits, Depends(get_rate_limits)]


def _get_mailer(request: Request) -> ResetMailer:
    mailer: ResetMailer = request.app.state.reset_mailer
    return mailer


MailerDep = Annotated[ResetMailer, Depends(_get_mailer)]


def _get_verify_mailer(request: Request) -> VerifyMailer:
    mailer: VerifyMailer = request.app.state.verify_mailer
    return mailer


VerifyMailerDep = Annotated[VerifyMailer, Depends(_get_verify_mailer)]


def _check_origin(request: Request, auth: AuthDep) -> None:
    """Route-level dependency: runs before the cookie is read or the database is touched."""
    require_trusted_origin(request, auth.trusted_origins)


def _require_signing(auth: AuthComponents) -> AccessTokenService:
    if auth.access_tokens is None:
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Authentication is not available")
    return auth.access_tokens


def _set_refresh_cookie(
    response: Response, auth: AuthComponents, *, token: str, expires_at: datetime
) -> None:
    max_age = int((expires_at - auth.clock()).total_seconds())
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        token,
        max_age=max(max_age, 1),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=auth.refresh_cookie_secure,
    )


def _token_response(result: LoginResult) -> TokenResponse:
    return TokenResponse(
        access_token=result.access_token.token,
        expires_in=result.access_token.expires_in,
        user=_user_response(result.user),
    )


def _user_response(user: UserView) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        email_verified=user.email_verified,
        privacy_policy_version=user.privacy_policy_version,
    )


@router.post("/register", status_code=201, response_model=UserResponse)
async def register(
    body: RegisterRequest,
    response: Response,
    background: BackgroundTasks,
    session: SessionDep,
    auth: AuthDep,
    limits: LimitsDep,
    mailer: VerifyMailerDep,
) -> UserResponse:
    # Every request that passed validation counts, a 409 included: the answer must not show
    # whether the email exists. A request that failed validation has no usable email.
    async with rate_limited(
        limits.store,
        limits.register,
        email_key(body.email),
        counts=counts_always,
        reset_on_success=False,
    ):
        user = await register_user(
            session,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
            policy_version=body.accepted_policy_version,
        )
    # The verification email goes after the response (DEC-33).
    issued = await issue_verification(
        session, user_id=user.id, ttl=timedelta(hours=mailer.ttl_hours), clock=auth.clock
    )
    background.add_task(mailer.send, issued, body.locale)
    response.headers["Cache-Control"] = "no-store"
    return _user_response(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    limits: LimitsDep,
    request: Request,
    user_agent: Annotated[str | None, Header()] = None,
) -> TokenResponse:
    # Checked first, so nothing is hashed or stored when signing is not configured.
    access_tokens = _require_signing(auth)
    # The limit is checked before any password is hashed. Only a wrong email or password
    # counts (401); a disabled account (403) does not, and a sign-in clears the counter.
    # A browser that signed in to this account before has a counter of its own, so wrong
    # passwords sent by others (the shared email counter) cannot keep the owner out.
    account = email_key(body.email)
    device = limits.devices.device_for(request, account)
    async with rate_limited(
        limits.store,
        limits.login_device if device else limits.login,
        device or account,
        counts=counts_invalid_credentials,
        reset_on_success=True,
    ):
        result = await login_user(
            session,
            email=body.email,
            password=body.password,
            user_agent=user_agent,
            access_tokens=access_tokens,
            clock=auth.clock,
        )
    _set_refresh_cookie(
        response, auth, token=result.refresh_token, expires_at=result.refresh_expires_at
    )
    limits.devices.remember(response, account, device)
    response.headers["Cache-Control"] = "no-store"
    return _token_response(result)


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(_check_origin)])
async def refresh(
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
    user_agent: Annotated[str | None, Header()] = None,
) -> TokenResponse:
    access_tokens = _require_signing(auth)
    result = await refresh_session(
        session,
        token=refresh_token,
        user_agent=user_agent,
        access_tokens=access_tokens,
        clock=auth.clock,
    )
    _set_refresh_cookie(
        response, auth, token=result.refresh_token, expires_at=result.refresh_expires_at
    )
    response.headers["Cache-Control"] = "no-store"
    return _token_response(result)


@router.post("/logout", status_code=204, dependencies=[Depends(_check_origin)])
async def logout(
    session: SessionDep,
    auth: AuthDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> Response:
    await logout_session(session, token=refresh_token, clock=auth.clock)
    response = Response(status_code=204)
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=auth.refresh_cookie_secure,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/password/forgot", status_code=202)
async def forgot_password(
    body: ForgotPasswordRequest,
    background: BackgroundTasks,
    session: SessionDep,
    auth: AuthDep,
    limits: LimitsDep,
    mailer: MailerDep,
) -> Response:
    # The same 202 whether or not the email has an account, and every request counts, so
    # neither the answer nor the limit says which emails are registered. The email is sent
    # after the response, so the time taken does not say it either.
    async with rate_limited(
        limits.store,
        limits.forgot_password,
        email_key(body.email),
        counts=counts_always,
        reset_on_success=False,
    ):
        issued = await request_password_reset(
            session,
            email=body.email,
            ttl=timedelta(minutes=mailer.ttl_minutes),
            clock=auth.clock,
        )
    if issued is not None:
        background.add_task(mailer.send, issued, body.locale)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@router.post("/password/reset", status_code=204)
async def password_reset(
    body: ResetPasswordRequest, session: SessionDep, auth: AuthDep
) -> Response:
    # No rate limit: a token is 256 random bits, so there is nothing to guess, and a dead link
    # is refused before any password is hashed.
    await reset_password(session, token=body.token, new_password=body.password, clock=auth.clock)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


async def _signed_in(
    session: AsyncSession, auth: AuthComponents, authorization: str | None
) -> UserView:
    return await get_current_user(
        session, authorization=authorization, access_tokens=_require_signing(auth)
    )


AuthorizationHeader = Annotated[str | None, Header()]


@router.post("/email/verify", status_code=204)
async def email_verify(body: VerifyEmailRequest, session: SessionDep, auth: AuthDep) -> Response:
    # No rate limit, as for password reset: a token is 256 random bits, nothing to guess.
    await verify_email(session, token=body.token, clock=auth.clock)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@users_router.post("/me/email-verification", status_code=202)
async def resend_verification(
    body: ResendVerificationRequest,
    background: BackgroundTasks,
    session: SessionDep,
    auth: AuthDep,
    limits: LimitsDep,
    mailer: VerifyMailerDep,
    authorization: AuthorizationHeader = None,
) -> Response:
    user = await _signed_in(session, auth, authorization)
    # Shares the per-email limit of forgotten-password emails: it caps what one address gets.
    async with rate_limited(
        limits.store,
        limits.forgot_password,
        email_key(user.email),
        counts=counts_always,
        reset_on_success=False,
    ):
        issued = await issue_verification(
            session, user_id=user.id, ttl=timedelta(hours=mailer.ttl_hours), clock=auth.clock
        )
    background.add_task(mailer.send, issued, body.locale)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@users_router.post("/me/privacy-consent", status_code=204)
async def privacy_consent(
    body: PrivacyConsentRequest,
    session: SessionDep,
    auth: AuthDep,
    authorization: AuthorizationHeader = None,
) -> Response:
    """The signed-in user agrees to a version of the privacy policy (DEC-35)."""
    user = await _signed_in(session, auth, authorization)
    if user.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "Permission denied")
    await record_privacy_consent(
        session, user_id=user.id, policy_version=body.policy_version, clock=auth.clock
    )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@admin_router.post("/email-verification", status_code=204)
async def admin_mark_verified(
    body: MarkVerifiedRequest,
    session: SessionDep,
    auth: AuthDep,
    authorization: AuthorizationHeader = None,
) -> Response:
    """An ADMIN marks an account verified on the owner's word (DEC-33)."""
    actor = await _signed_in(session, auth, authorization)
    if actor.role != "ADMIN" or actor.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "Permission denied")
    await mark_verified(session, email=body.email, clock=auth.clock)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@users_router.get("/me", response_model=UserResponse)
async def me(
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    authorization: Annotated[str | None, Header()] = None,
) -> UserResponse:
    user = await get_current_user(
        session, authorization=authorization, access_tokens=_require_signing(auth)
    )
    response.headers["Cache-Control"] = "no-store"
    return _user_response(user)


@users_router.get("/me/identities", response_model=IdentitiesResponse)
async def identities(
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    authorization: Annotated[str | None, Header()] = None,
) -> IdentitiesResponse:
    view = await list_identities(
        session, authorization=authorization, access_tokens=_require_signing(auth)
    )
    response.headers["Cache-Control"] = "no-store"
    return IdentitiesResponse(
        has_password=view.has_password,
        identities=[
            IdentityResponse(provider="GOOGLE", email=email) for _provider, email in view.identities
        ],
    )


@users_router.get("/me/addresses", response_model=AddressList)
async def my_addresses(
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    authorization: AuthorizationHeader = None,
) -> AddressList:
    user = await _signed_in(session, auth, authorization)
    response.headers["Cache-Control"] = "no-store"
    return await list_addresses(session, user)


@users_router.post("/me/addresses", status_code=201, response_model=Address)
async def add_my_address(
    body: AddressInput,
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    authorization: AuthorizationHeader = None,
) -> Address:
    user = await _signed_in(session, auth, authorization)
    response.headers["Cache-Control"] = "no-store"
    return await add_address(session, user, body)


@users_router.patch("/me/addresses/{address_id}", response_model=Address)
async def update_my_address(
    address_id: UUID,
    body: AddressPatch,
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    authorization: AuthorizationHeader = None,
) -> Address:
    user = await _signed_in(session, auth, authorization)
    response.headers["Cache-Control"] = "no-store"
    return await update_address(session, user, address_id, body)


@users_router.delete("/me/addresses/{address_id}", status_code=204)
async def delete_my_address(
    address_id: UUID, session: SessionDep, auth: AuthDep, authorization: AuthorizationHeader = None
) -> Response:
    user = await _signed_in(session, auth, authorization)
    await delete_address(session, user, address_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
