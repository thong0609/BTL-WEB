"""Service factory; DB and broker resources are bounded by lifespan.

Emails are sent by the worker (commerce_notification.worker --consume). The HTTP app
serves health checks; the live order-status stream is added next to them.
"""

from fastapi import FastAPI

from commerce_backend_common.application import build_app, combine_lifespans
from commerce_backend_common.database_lifespan import database_lifespan
from commerce_backend_common.messaging_lifespan import broker_lifespan
from commerce_notification.db import SPEC
from commerce_notification.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    return build_app(
        config, combine_lifespans(database_lifespan(config, SPEC), broker_lifespan(config))
    )
