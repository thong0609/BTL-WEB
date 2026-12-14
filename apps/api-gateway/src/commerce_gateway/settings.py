"""api-gateway configuration, with an explicit service-local env file."""

from pathlib import Path
from typing import Literal

from pydantic import Field, HttpUrl, field_validator
from pydantic_settings import SettingsConfigDict

from commerce_backend_common.settings import ServiceSettings


class Settings(ServiceSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env")
    service_name: Literal["api-gateway"] = "api-gateway"
    http_port: int = Field(default=3000, ge=1024, le=65535)

    identity_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3001")
    catalog_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3002")
    inventory_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3003")
    order_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3004")
    payment_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3005")
    # Placing an order waits on Identity, Catalog and the Order database, each with its own
    # HTTP_TIMEOUT_SECONDS, so the gateway must wait longer than any one of them. Keep it
    # below the web proxy (30 s) and the browser's order timeout (28 s).
    order_timeout_seconds: float = Field(default=25, gt=0, le=60)

    @field_validator(
        "identity_base_url",
        "catalog_base_url",
        "inventory_base_url",
        "order_base_url",
        "payment_base_url",
    )
    @classmethod
    def validate_catalog_origin(cls, value: HttpUrl) -> HttpUrl:
        if (
            value.username
            or value.password
            or value.query
            or value.fragment
            or value.path not in {None, "/"}
        ):
            raise ValueError("Service URL must be an HTTP(S) origin without credentials or path")
        return value
