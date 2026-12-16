"""Service factory; DB resources are optional and bounded by lifespan."""

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import FastAPI

from commerce_backend_common.application import build_app, combine_lifespans
from commerce_backend_common.database_lifespan import database_lifespan
from commerce_identity.api import admin_router, router, users_router
from commerce_identity.components import auth_lifespan
from commerce_identity.db import SPEC
from commerce_identity.google_api import google_router
from commerce_identity.rate_limit import build_rate_limits, register_rate_limit_handler
from commerce_identity.reset_mail import Transport, build_mailer
from commerce_identity.settings import Settings
from commerce_identity.verify_mail import build_verify_mailer


def create_app(
    settings: Settings | None = None,
    *,
    clock: Callable[[], datetime] | None = None,
    mail_transport: Transport | None = None,
) -> FastAPI:
    config = settings if settings is not None else Settings()
    app = build_app(
        config, combine_lifespans(database_lifespan(config, SPEC), auth_lifespan(config, clock))
    )
    # Built here, not in the lifespan, so it exists as soon as the app does. The same clock as
    # the tokens, so tests drive both with one fake clock.
    app.state.rate_limits = build_rate_limits(config, clock or (lambda: datetime.now(UTC)))
    register_rate_limit_handler(app)
    # Opens no connection until an email is sent. Tests pass a transport that keeps messages.
    app.state.reset_mailer = build_mailer(config, mail_transport)
    app.state.verify_mailer = build_verify_mailer(config, mail_transport)
    app.include_router(router)
    app.include_router(google_router)
    app.include_router(users_router)
    app.include_router(admin_router)
    return app
