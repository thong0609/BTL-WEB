"""payment-service configuration, with an explicit service-local env file."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from commerce_backend_common.database import DatabaseSettings


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env")
    service_name: Literal["payment-service"] = "payment-service"
    http_port: int = Field(default=3005, ge=1024, le=65535)
    db_schema: Literal["commerce_payments"] = "commerce_payments"
    identity_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3001")
    # Bearer credential the Order service sends to /internal/payments/*.
    internal_service_token: SecretStr | None = None
    payos_mode: Literal["stub", "live"] = "stub"
    payos_base_url: str = "https://api-merchant.payos.vn"
    payos_client_id: SecretStr | None = None
    payos_api_key: SecretStr | None = None
    payos_checksum_key: SecretStr | None = None
    payos_return_url: HttpUrl = HttpUrl("http://localhost:3100/orders/pay/return")
    payos_cancel_url: HttpUrl = HttpUrl("http://localhost:3100/orders/pay/cancel")
    # How long the customer has to transfer; an unpaid attempt then fails and the order is
    # cancelled. Late webhooks are still accepted for PAYOS_LATE_WEBHOOK_SECONDS after it.
    payos_link_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    payos_late_webhook_seconds: int = Field(default=120, ge=0, le=3600)

    @model_validator(mode="after")
    def payos_live_requires_credentials(self) -> Settings:
        if self.payos_mode != "live":
            return self
        missing = [
            name
            for name, value in (
                ("PAYOS_CLIENT_ID", self.payos_client_id),
                ("PAYOS_API_KEY", self.payos_api_key),
                ("PAYOS_CHECKSUM_KEY", self.payos_checksum_key),
            )
            if value is None or not value.get_secret_value().strip()
        ]
        if missing:
            raise ValueError(f"payos_mode=live requires: {', '.join(missing)}")
        return self

    @field_validator("identity_base_url")
    @classmethod
    def upstream_origin(cls, value: HttpUrl) -> HttpUrl:
        if (
            value.username
            or value.password
            or value.query
            or value.fragment
            or value.path not in {None, "/"}
        ):
            raise ValueError("Upstream URL must be an HTTP(S) origin without credentials or path")
        if value.scheme != "https" and value.host not in {
            "localhost",
            "127.0.0.1",
            "::1",
            "identity-service",
        }:
            raise ValueError("Cross-host upstream connections require HTTPS")
        return value
