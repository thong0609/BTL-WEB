"""Service factory; DB, broker and Identity client resources are bounded by lifespan."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from commerce_backend_common.application import build_app, combine_lifespans
from commerce_backend_common.database_lifespan import database_lifespan
from commerce_backend_common.messaging_lifespan import broker_lifespan
from commerce_payment.api import router as payment_router
from commerce_payment.db import SPEC
from commerce_payment.settings import Settings


def create_app(
    settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    config = settings if settings is not None else Settings()

    @asynccontextmanager
    async def upstreams(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            base_url=str(config.identity_base_url),
            timeout=httpx.Timeout(config.http_timeout_seconds),
            limits=httpx.Limits(max_connections=config.http_max_connections),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as identity:
            app.state.identity_client = identity
            yield

    app = build_app(
        config,
        combine_lifespans(database_lifespan(config, SPEC), broker_lifespan(config), upstreams),
    )
    app.include_router(payment_router)
    return app
