"""Public authentication routes (mounted under /api/v1)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common.errors import ServiceError
from commerce_identity.auth_service import UserView, login_user, register_user
from commerce_identity.components import AuthComponents, get_auth
from commerce_identity.db import session_dependency
from commerce_identity.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse

REFRESH_COOKIE_NAME = "refreshToken"
REFRESH_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

SessionDep = Annotated[AsyncSession, Depends(session_dependency)]
AuthDep = Annotated[AuthComponents, Depends(get_auth)]


def _user_response(user: UserView) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
    )


@router.post("/register", status_code=201, response_model=UserResponse)
async def register(body: RegisterRequest, response: Response, session: SessionDep) -> UserResponse:
    user = await register_user(
        session, email=body.email, full_name=body.full_name, password=body.password
    )
    response.headers["Cache-Control"] = "no-store"
    return _user_response(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    response: Response,
    session: SessionDep,
    auth: AuthDep,
    user_agent: Annotated[str | None, Header()] = None,
) -> TokenResponse:
    if auth.access_tokens is None:
        # Checked first, so nothing is hashed or stored when signing is not configured.
        raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Authentication is not available")
    result = await login_user(
        session,
        email=body.email,
        password=body.password,
        user_agent=user_agent,
        access_tokens=auth.access_tokens,
        clock=auth.clock,
    )
    max_age = int((result.refresh_expires_at - auth.clock()).total_seconds())
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        result.refresh_token,
        max_age=max(max_age, 1),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=auth.refresh_cookie_secure,
    )
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=result.access_token.token,
        expires_in=result.access_token.expires_in,
        user=_user_response(result.user),
    )
