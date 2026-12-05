"""Service factory; DB resources are optional and bounded by lifespan."""

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from commerce_backend_common.application import build_app, combine_lifespans
from commerce_backend_common.database_lifespan import database_lifespan
from commerce_identity.api import router, users_router
from commerce_identity.components import auth_lifespan
from commerce_identity.db import SPEC
from commerce_identity.google_api import google_router
from commerce_identity.settings import Settings


def create_app(
    settings: Settings | None = None, *, clock: Callable[[], datetime] | None = None
) -> FastAPI:
    config = settings if settings is not None else Settings()
    app = build_app(
        config, combine_lifespans(database_lifespan(config, SPEC), auth_lifespan(config, clock))
    )
    app.include_router(router)
    app.include_router(google_router)
    app.include_router(users_router)
    return app
