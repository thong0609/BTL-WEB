"""Service factory; DB resources are optional and bounded by lifespan."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from commerce_backend_common.application import build_app, combine_lifespans
from commerce_backend_common.database_lifespan import database_lifespan
from commerce_backend_common.messaging_lifespan import broker_lifespan
from commerce_order.api.admin import router as admin_router
from commerce_order.api.coupons import router as coupons_router
from commerce_order.api.customer import router as customer_router
from commerce_order.api.dependencies import TokenVerifier
from commerce_order.api.lookup import router as lookup_router
from commerce_order.api.questions import admin_router as question_admin_router
from commerce_order.api.questions import customer_router as question_customer_router
from commerce_order.api.questions import public_router as question_public_router
from commerce_order.api.reports import public_router as best_sellers_router
from commerce_order.api.reports import router as reports_router
from commerce_order.api.reviews import admin_router as review_admin_router
from commerce_order.api.reviews import customer_router as review_customer_router
from commerce_order.api.reviews import public_router as review_public_router
from commerce_order.clients.catalog import CatalogClient
from commerce_order.clients.identity import IdentityTokenVerifier
from commerce_order.db import SPEC
from commerce_order.services.lookup import LookupLimiter
from commerce_order.services.quote import QuoteService
from commerce_order.settings import Settings


def create_app(
    settings: Settings | None = None,
    *,
    token_verifier: TokenVerifier | None = None,
    catalog_transport: httpx.AsyncBaseTransport | None = None,
    identity_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    config = settings if settings is not None else Settings()

    def upstream(base_url: object, transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=str(base_url),
            timeout=httpx.Timeout(config.http_timeout_seconds),
            limits=httpx.Limits(max_connections=config.http_max_connections),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    @asynccontextmanager
    async def upstream_resources(app: FastAPI) -> AsyncIterator[None]:
        async with (
            upstream(config.catalog_base_url, catalog_transport) as client,
            upstream(config.identity_base_url, identity_transport) as identity,
        ):
            app.state.catalog_client = client
            app.state.identity_client = identity
            app.state.catalog = CatalogClient(client, config.catalog_service_token)
            app.state.quote_service = QuoteService(app.state.catalog, config.shipping_policy())
            # An injected verifier (tests) wins; otherwise Identity vouches for every token.
            app.state.token_verifier = token_verifier or IdentityTokenVerifier(identity)
            try:
                yield
            finally:
                app.state.token_verifier = token_verifier

    app = build_app(
        config,
        combine_lifespans(
            database_lifespan(config, SPEC), broker_lifespan(config), upstream_resources
        ),
    )
    app.state.token_verifier = token_verifier
    app.state.lookup_limiter = LookupLimiter()
    app.include_router(lookup_router)
    app.include_router(customer_router)
    app.include_router(admin_router)
    app.include_router(coupons_router)
    app.include_router(review_public_router)
    app.include_router(review_customer_router)
    app.include_router(review_admin_router)
    app.include_router(reports_router)
    app.include_router(best_sellers_router)
    app.include_router(question_public_router)
    app.include_router(question_customer_router)
    app.include_router(question_admin_router)
    return app
