"""notification-service configuration, with an explicit service-local env file."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from commerce_backend_common.database import DatabaseSettings

LOCAL_SMTP_HOSTS = {"localhost", "127.0.0.1", "::1", "mailpit"}


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env")
    service_name: Literal["notification-service"] = "notification-service"
    http_port: int = Field(default=3006, ge=1024, le=65535)
    db_schema: Literal["commerce_notifications"] = "commerce_notifications"

    # Mailpit by default: it keeps every message for viewing and delivers none.
    smtp_host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_timeout_seconds: float = Field(default=10, gt=0, le=60)
    mail_from: str = Field(default="Commerce <no-reply@commerce.local>", max_length=320)
    # Links in the emails point here (the shop's web origin).
    web_base_url: HttpUrl = HttpUrl("http://localhost:3100")
    # After this many failed SMTP attempts an email is marked FAILED and not retried.
    notification_max_attempts: int = Field(default=8, ge=1, le=50)

    @field_validator("smtp_username", "smtp_password", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        # Compose passes SMTP_USERNAME= when the developer left it out.
        return None if value == "" else value

    @model_validator(mode="after")
    def safe_smtp(self) -> Self:
        if (self.smtp_username is None) != (self.smtp_password is None):
            raise ValueError("Set both SMTP_USERNAME and SMTP_PASSWORD, or neither")
        if self.smtp_security == "none" and (
            self.smtp_username is not None or self.smtp_host not in LOCAL_SMTP_HOSTS
        ):
            raise ValueError("Plain SMTP is only for a local catcher without credentials")
        if any(c in self.mail_from for c in "\r\n"):
            raise ValueError("MAIL_FROM must be a single line")
        return self
