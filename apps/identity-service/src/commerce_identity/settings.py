"""identity-service configuration, with an explicit service-local env file."""

from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import NoDecode, SettingsConfigDict

from commerce_backend_common.database import DatabaseSettings
from commerce_identity.google_oauth import DEFAULT_RESULT_PATH, parse_result_path
from commerce_identity.origins import parse_trusted_origins

LOCAL_SMTP_HOSTS = {"localhost", "127.0.0.1", "::1", "mailpit"}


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
    rate_limit_forgot_attempts: int = Field(default=3, ge=1)
    rate_limit_forgot_window_seconds: int = Field(default=3600, ge=1)
    # Upper bound on counters kept in memory.
    rate_limit_max_keys: int = Field(default=100_000, ge=1)

    # Password reset emails. Mailpit by default: it keeps every message and delivers none.
    # Same rules as notification-service, which sends the order emails.
    reset_link_ttl_minutes: int = Field(default=30, ge=5, le=24 * 60)
    # Email verification links (DEC-33).
    verify_link_ttl_hours: int = Field(default=24, ge=1, le=7 * 24)
    smtp_host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_timeout_seconds: float = Field(default=10, gt=0, le=60)
    mail_from: str = Field(default="Commerce <no-reply@commerce.local>", max_length=320)
    # The reset link points here (the shop's web origin). Configuration, never the request.
    web_base_url: HttpUrl = HttpUrl("http://localhost:3100")

    @field_validator("auth_trusted_origins", mode="before")
    @classmethod
    def _parse_trusted_origins(cls, value: str | Collection[str]) -> tuple[str, ...]:
        return parse_trusted_origins(value)

    @field_validator("smtp_username", "smtp_password", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        # Compose passes SMTP_USERNAME= when the developer left it out.
        return None if value == "" else value

    @model_validator(mode="after")
    def _safe_smtp(self) -> Self:
        if (self.smtp_username is None) != (self.smtp_password is None):
            raise ValueError("Set both SMTP_USERNAME and SMTP_PASSWORD, or neither")
        if self.smtp_security == "none" and (
            self.smtp_username is not None or self.smtp_host not in LOCAL_SMTP_HOSTS
        ):
            raise ValueError("Plain SMTP is only for a local catcher without credentials")
        if any(c in self.mail_from for c in "\r\n"):
            raise ValueError("MAIL_FROM must be a single line")
        return self

    @field_validator("google_result_redirect_path")
    @classmethod
    def _parse_result_path(cls, value: str) -> str:
        return parse_result_path(value)
