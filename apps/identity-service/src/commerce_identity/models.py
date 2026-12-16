"""Identity-owned persistence models."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from commerce_identity.db import SPEC, Base


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UpdatedAtMixin:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("role IN ('CUSTOMER','ADMIN')", name="role_valid"),
        CheckConstraint("status IN ('ACTIVE','DISABLED')", name="status_valid"),
        CheckConstraint(
            "(privacy_consent_at IS NULL) = (privacy_policy_version IS NULL)",
            name="privacy_consent_complete",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    # When the owner proved the mailbox (DEC-33): an emailed link, a password reset, Google, or
    # an ADMIN on the owner's word. NULL until then; accounts older than DEC-33 were backfilled.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the owner agreed to the privacy policy, and to which version (DEC-35, a date such
    # as "2026-12-16"). NULL for accounts made before, and for Google sign-ups until asked.
    privacy_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    privacy_policy_version: Mapped[str | None] = mapped_column(String(10))


class RefreshSession(CreatedAtMixin, Base):
    __tablename__ = "refresh_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at <= family_expires_at", name="expires_within_family"),
        CheckConstraint(
            "replaced_by_id IS NULL OR revoked_at IS NOT NULL", name="replaced_requires_revoked"
        ),
        CheckConstraint("replaced_by_id IS NULL OR replaced_by_id <> id", name="not_self_replaced"),
        Index(
            "uq_refresh_sessions_one_unrevoked_per_family",
            "family_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_refresh_sessions_user_id_revoked_at", "user_id", "revoked_at"),
        Index("ix_refresh_sessions_family_expires_at", "family_expires_at"),
        Index("ix_refresh_sessions_replaced_by_id", "replaced_by_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SPEC.schema}.users.id", ondelete="RESTRICT"), nullable=False
    )
    family_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    family_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(f"{SPEC.schema}.refresh_sessions.id")
    )
    user_agent: Mapped[str | None] = mapped_column(Text)


class UserIdentity(CreatedAtMixin, Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint(
            "provider", "provider_subject", name="uq_user_identities_provider_provider_subject"
        ),
        UniqueConstraint("user_id", "provider", name="uq_user_identities_user_id_provider"),
        CheckConstraint("provider IN ('GOOGLE')", name="provider_valid"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SPEC.schema}.users.id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_email: Mapped[str | None] = mapped_column(String(254))


class PasswordResetToken(CreatedAtMixin, Base):
    """One emailed link to set a new password. Only the SHA-256 of the token is stored."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        Index("ix_password_reset_tokens_user_id_used_at", "user_id", "used_at"),
        Index("ix_password_reset_tokens_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SPEC.schema}.users.id", ondelete="RESTRICT"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Set when the link was used, or when a newer link replaced it. Never cleared.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailVerificationToken(CreatedAtMixin, Base):
    """One emailed link proving the account's mailbox (DEC-33). Only the SHA-256 is stored."""

    __tablename__ = "email_verification_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_email_verification_tokens_token_hash"),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        Index("ix_email_verification_tokens_user_id_used_at", "user_id", "used_at"),
        Index("ix_email_verification_tokens_expires_at", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SPEC.schema}.users.id", ondelete="RESTRICT"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Set when the link was used, or when a newer link replaced it. Never cleared.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserAddress(CreatedAtMixin, UpdatedAtMixin, Base):
    """A saved delivery address. Orders copy the address; they never point at this row."""

    __tablename__ = "user_addresses"
    __table_args__ = (
        CheckConstraint("province_code ~ '^[0-9]{2}$'", name="province_code_format"),
        CheckConstraint("ward_code ~ '^[0-9]{5}$'", name="ward_code_format"),
        CheckConstraint("phone ~ '^[+]?[0-9]{8,15}$'", name="phone_format"),
        CheckConstraint("length(recipient_name) >= 1", name="recipient_name_nonempty"),
        CheckConstraint("length(street_address) >= 1", name="street_address_nonempty"),
        Index("ix_user_addresses_user_id", "user_id"),
        # At most one default address per user.
        Index(
            "uq_user_addresses_one_default_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SPEC.schema}.users.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str | None] = mapped_column(String(40))
    recipient_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(16), nullable=False)
    province_code: Mapped[str] = mapped_column(String(2), nullable=False)
    ward_code: Mapped[str] = mapped_column(String(5), nullable=False)
    street_address: Mapped[str] = mapped_column(String(300), nullable=False)
    is_default: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
