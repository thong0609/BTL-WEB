"""order-service configuration, with an explicit service-local env file."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict

from commerce_backend_common.database import DatabaseSettings
from commerce_order.domain.money import PG_BIGINT_MAX, parse_money_string
from commerce_order.domain.shipping import REGIONS, ShippingPolicy


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", hide_input_in_errors=True
    )
    service_name: Literal["order-service"] = "order-service"
    http_port: int = Field(default=3004, ge=1024, le=65535)
    db_schema: Literal["commerce_orders"] = "commerce_orders"
    identity_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3001")
    catalog_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3002")
    catalog_service_token: SecretStr | None = None
    inventory_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3003")
    payment_base_url: HttpUrl = HttpUrl("http://127.0.0.1:3005")
    inventory_service_token: SecretStr | None = None
    payment_service_token: SecretStr | None = None
    shipping_fee_amount: int | None = Field(default=None, ge=0, le=PG_BIGINT_MAX)
    # Fees by zone (DEC-24); each one left unset is SHIPPING_FEE_AMOUNT.
    shipping_origin_province: str = "79"
    shipping_fee_same_province: int | None = Field(default=None, ge=0, le=PG_BIGINT_MAX)
    shipping_fee_same_region: int | None = Field(default=None, ge=0, le=PG_BIGINT_MAX)
    shipping_fee_other_region: int | None = Field(default=None, ge=0, le=PG_BIGINT_MAX)
    free_shipping_min_subtotal: int | None = Field(default=None, ge=1, le=PG_BIGINT_MAX)
    order_outbox_batch_size: int = Field(default=20, ge=1, le=100)
    order_outbox_lease_seconds: float = Field(default=60, ge=1, le=3600)
    order_outbox_max_attempts: int = Field(default=10, ge=1, le=100)
    order_worker_poll_seconds: float = Field(default=0.5, ge=0.05, le=60)
    order_recovery_enabled: bool = False
    order_recovery_batch_size: int = Field(default=10, ge=1, le=100)
    order_recovery_stale_seconds: float = Field(default=300, ge=0, le=86400)
    order_recovery_lease_seconds: float = Field(default=60, ge=1, le=3600)
    order_recovery_poll_seconds: float = Field(default=10, ge=0.05, le=3600)
    order_recovery_max_attempts: int = Field(default=5, ge=1, le=100)
    order_event_max_attempts: int = Field(default=4, ge=1, le=20)
    order_event_retry_delays_ms: list[Annotated[int, Field(strict=True, ge=10, le=3600000)]] = (
        Field(default=[1000, 5000, 30000], min_length=1, max_length=10)
    )

    @field_validator(
        "identity_base_url", "catalog_base_url", "inventory_base_url", "payment_base_url"
    )
    @classmethod
    def catalog_origin(cls, value: HttpUrl) -> HttpUrl:
        if (
            value.username
            or value.password
            or value.query
            or value.fragment
            or value.path not in {None, "/"}
        ):
            raise ValueError("Service URL must be an HTTP(S) origin without credentials or path")
        return value

    @field_validator("shipping_origin_province")
    @classmethod
    def known_province(cls, value: str) -> str:
        if value not in REGIONS:
            raise ValueError("Shipping origin must be the code of one of the 34 provinces")
        return value

    def shipping_policy(self) -> ShippingPolicy | None:
        """None when a zone has no fee at all: quotes then answer 503, as before."""
        fees = [
            self.shipping_fee_amount if fee is None else fee
            for fee in (
                self.shipping_fee_same_province,
                self.shipping_fee_same_region,
                self.shipping_fee_other_region,
            )
        ]
        if any(fee is None for fee in fees):
            return None
        same_province, same_region, other_region = (int(fee or 0) for fee in fees)
        return ShippingPolicy(
            self.shipping_origin_province,
            same_province,
            same_region,
            other_region,
            self.free_shipping_min_subtotal,
        )

    @field_validator(
        "shipping_fee_amount",
        "shipping_fee_same_province",
        "shipping_fee_same_region",
        "shipping_fee_other_region",
        "free_shipping_min_subtotal",
        mode="before",
    )
    @classmethod
    def integer_fee(cls, value: object) -> object:
        if value is None or type(value) is int:
            return value
        if isinstance(value, str):
            return parse_money_string(value)
        raise ValueError("Shipping fee must be a nonnegative integer")

    @field_validator("catalog_service_token", "inventory_service_token", "payment_service_token")
    @classmethod
    def service_credential(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            token = value.get_secret_value()
            if not token or len(token) > 4096 or any(not 33 <= ord(char) <= 126 for char in token):
                raise ValueError("Catalog service credential must be a nonempty HTTP bearer token")
        return value
