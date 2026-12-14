"""Gateway lifespan owns one bounded async HTTP client per upstream service."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx
from fastapi import FastAPI

from commerce_backend_common.application import build_app
from commerce_gateway.api import router
from commerce_gateway.catalog import router as catalog_router
from commerce_gateway.identity import router as identity_router
from commerce_gateway.inventory import router as inventory_router
from commerce_gateway.orders import router as orders_router
from commerce_gateway.payments import router as payments_router
from commerce_gateway.settings import Settings


def no_cookie_jar() -> CookieJar:
    """A jar that never stores anything.

    One client serves every user. httpx would otherwise keep each Set-Cookie it sees (the
    refresh token of whoever logged in last) and attach it to later requests that carry no
    cookie, handing that session to anyone. Cookies travel only as explicit headers.
    """
    return CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    order_transport: httpx.AsyncBaseTransport | None = None,
    identity_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    config = settings if settings is not None else Settings()

    def upstream(
        base_url: object,
        upstream_transport: httpx.AsyncBaseTransport | None,
        timeout: float | None = None,
    ) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=str(base_url),
            timeout=httpx.Timeout(timeout or config.http_timeout_seconds),
            limits=httpx.Limits(max_connections=config.http_max_connections),
            follow_redirects=False,
            trust_env=False,
            cookies=no_cookie_jar(),
            transport=upstream_transport,
        )

    @asynccontextmanager
    async def resources(app: FastAPI) -> AsyncIterator[None]:
        async with (
            upstream(config.catalog_base_url, transport) as client,
            upstream(config.inventory_base_url, transport) as inventory,
            upstream(
                config.order_base_url, order_transport, config.order_timeout_seconds
            ) as order_client,
            upstream(config.payment_base_url, transport) as payment_client,
            upstream(config.identity_base_url, identity_transport) as identity_client,
        ):
            app.state.catalog_client = client
            app.state.inventory_client = inventory
            app.state.order_client = order_client
            app.state.payment_client = payment_client
            app.state.identity_client = identity_client
            yield

    app = build_app(config, resources)
    app.include_router(router)
    app.include_router(inventory_router)
    app.include_router(catalog_router)
    app.include_router(orders_router)
    app.include_router(payments_router)
    app.include_router(identity_router)
    return app
