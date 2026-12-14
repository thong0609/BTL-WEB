"""identity-service configuration, with an explicit service-local env file."""

from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import NoDecode, SettingsConfigDict

from commerce_backend_common.database import DatabaseSettings
from commerce_identity.google_oauth import DEFAULT_RESULT_PATH, parse_result_path
from commerce_identity.origins import parse_trusted_origins


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env")
    service_name: Literal["identity-service"] = "identity-service"
    http_port: int = Field(default=3001, ge=1024, le=65535)
    db_schema: Literal["commerce_identity"] = "commerce_identity"

    # Authentication. Secrets are optional here: values are validated and used by
    # the code that wires the auth modules, not by this class.
    jwt_issuer: str = Field(default="commerce-identity-service", min_length=1)
    jwt_private_key_pem: SecretStr | None = None
    oauth_cookie_secret: SecretStr | None = None
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str | None = None
    # Set true when browsers reach this service over HTTPS, so cookies get the Secure flag.
    # An explicit setting: a forwarded-protocol header from the client is not trusted.
    refresh_cookie_secure: bool = False
    # Origins allowed to call the endpoints that rely on the refresh cookie (DEC-17).
    # Comma-separated in the environment. Empty means those endpoints refuse every request.
    auth_trusted_origins: Annotated[tuple[str, ...], NoDecode] = ()
    # Frontend route that ``display=redirect`` sends the browser back to after Google. A path
    # fixed by configuration, never taken from the request, so it cannot be an open redirect.
    google_result_redirect_path: str = DEFAULT_RESULT_PATH

    # Rate limiting of login, register and link/begin (BE-4). Counters live in this process.
    # Every value must be at least 1; a zero or negative value stops the service at startup.
    rate_limit_login_attempts: int = Field(default=10, ge=1)
    rate_limit_login_window_seconds: int = Field(default=900, ge=1)
    rate_limit_register_attempts: int = Field(default=5, ge=1)
    rate_limit_register_window_seconds: int = Field(default=3600, ge=1)
    rate_limit_link_begin_attempts: int = Field(default=5, ge=1)
    rate_limit_link_begin_window_seconds: int = Field(default=900, ge=1)
    # Upper bound on counters kept in memory.
    rate_limit_max_keys: int = Field(default=100_000, ge=1)

    @field_validator("auth_trusted_origins", mode="before")
    @classmethod
    def _parse_trusted_origins(cls, value: str | Collection[str]) -> tuple[str, ...]:
        return parse_trusted_origins(value)

    @field_validator("google_result_redirect_path")
    @classmethod
    def _parse_result_path(cls, value: str) -> str:
        return parse_result_path(value)
