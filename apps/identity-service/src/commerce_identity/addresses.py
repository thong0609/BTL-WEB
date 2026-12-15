"""The address book: up to MAX_ADDRESSES saved delivery addresses per user, one of them default.

Every write locks the user's row first, so two tabs adding addresses at once cannot pass the
limit or leave two defaults. Province and ward codes are checked against the shared list of
administrative units; an address whose ward later disappears from that list is still returned,
with `current: false`, so the customer can fix it.
"""

import re
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_backend_common import divisions
from commerce_backend_common.errors import ServiceError
from commerce_backend_common.schemas import ApiModel, UtcDatetime
from commerce_identity.auth_service import UserView
from commerce_identity.models import User, UserAddress
from commerce_identity.text_safety import has_unstorable_text

MAX_ADDRESSES = 10
_PHONE = re.compile(r"\+?[0-9]{8,15}")


def _storable(value: str) -> str:
    if has_unstorable_text(value):
        raise ValueError("Text is not valid")
    return value


def _phone(value: object) -> object:
    # People type spaces, dots, dashes and brackets in phone numbers; they mean nothing.
    if isinstance(value, str):
        value = re.sub(r"[\s.()-]", "", value)
        if not _PHONE.fullmatch(value):
            raise ValueError("Phone has 8-15 digits and may start with +")
    return value


def _blank_is_none(value: str) -> str | None:
    return value or None


Label = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, max_length=40),
    AfterValidator(_storable),
    AfterValidator(_blank_is_none),
]
RecipientName = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=150),
    AfterValidator(_storable),
]
Street = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=3, max_length=300),
    AfterValidator(_storable),
]
Phone = Annotated[str, BeforeValidator(_phone), StringConstraints(strict=True)]
ProvinceCode = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{2}$")]
WardCode = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{5}$")]


class AddressInput(ApiModel):
    label: Label | None = None
    recipient_name: RecipientName
    phone: Phone
    province_code: ProvinceCode
    ward_code: WardCode
    street_address: Street
    is_default: StrictBool = False

    @model_validator(mode="after")
    def known_place(self) -> Self:
        if divisions.place(self.province_code, self.ward_code) is None:
            raise ValueError("wardCode is not a ward of provinceCode")
        return self


class AddressPatch(ApiModel):
    """Only the fields sent change. isDefault takes only true: choose another default instead."""

    label: Label | None = None
    recipient_name: RecipientName | None = None
    phone: Phone | None = None
    province_code: ProvinceCode | None = None
    ward_code: WardCode | None = None
    street_address: Street | None = None
    is_default: StrictBool | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one field")
        for name in self.model_fields_set - {"label"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} must not be null")
        if self.is_default is False:
            raise ValueError("isDefault only takes true; make another address the default")
        if ("province_code" in self.model_fields_set) != ("ward_code" in self.model_fields_set):
            raise ValueError("provinceCode and wardCode change together")
        if self.province_code is not None and self.ward_code is not None:
            if divisions.place(self.province_code, self.ward_code) is None:
                raise ValueError("wardCode is not a ward of provinceCode")
        return self


class Address(ApiModel):
    id: UUID
    label: str | None
    recipient_name: str
    phone: str
    province_code: str
    province_name: str | None
    ward_code: str
    ward_name: str | None
    street_address: str
    # "street, ward, province"; null when the ward is no longer in the list of units.
    full_address: str | None
    is_default: bool
    current: bool
    created_at: UtcDatetime
    updated_at: UtcDatetime


class AddressList(ApiModel):
    items: list[Address]
    limit: Annotated[int, Field(ge=1)] = MAX_ADDRESSES


def view(row: UserAddress) -> Address:
    found = divisions.place(row.province_code, row.ward_code)
    province = divisions.provinces().get(row.province_code)
    return Address(
        id=row.id,
        label=row.label,
        recipient_name=row.recipient_name,
        phone=row.phone,
        province_code=row.province_code,
        province_name=province.name if province else None,
        ward_code=row.ward_code,
        ward_name=found.ward_name if found else None,
        street_address=row.street_address,
        full_address=divisions.full_address(row.street_address, found) if found else None,
        is_default=row.is_default,
        current=found is not None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _require_active(user: UserView) -> None:
    if user.status != "ACTIVE":
        raise ServiceError(403, "FORBIDDEN", "Permission denied")


def _ordered(user_id: UUID) -> Select[UserAddress]:
    return (
        select(UserAddress)
        .where(UserAddress.user_id == user_id)
        .order_by(UserAddress.is_default.desc(), UserAddress.updated_at.desc(), UserAddress.id)
    )


async def _lock_user(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())


async def _owned(session: AsyncSession, user_id: UUID, address_id: UUID) -> UserAddress:
    row = await session.scalar(
        select(UserAddress)
        .where(UserAddress.id == address_id, UserAddress.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise ServiceError(404, "NOT_FOUND", "Resource not found")
    return row


async def _clear_default(session: AsyncSession, user_id: UUID) -> None:
    current = await session.scalar(
        select(UserAddress).where(UserAddress.user_id == user_id, UserAddress.is_default)
    )
    if current is not None:
        current.is_default = False
        await session.flush()  # the unique index allows one default at a time


async def list_addresses(session: AsyncSession, user: UserView) -> AddressList:
    _require_active(user)
    async with session.begin():
        rows = (await session.scalars(_ordered(user.id))).all()
        return AddressList(items=[view(row) for row in rows])


async def add_address(session: AsyncSession, user: UserView, body: AddressInput) -> Address:
    _require_active(user)
    async with session.begin():
        await _lock_user(session, user.id)
        count = await session.scalar(
            select(func.count()).select_from(UserAddress).where(UserAddress.user_id == user.id)
        )
        if (count or 0) >= MAX_ADDRESSES:
            raise ServiceError(
                409,
                "ADDRESS_LIMIT_REACHED",
                "The address book is full",
                details={"limit": MAX_ADDRESSES},
            )
        # The first address is the default whatever was asked.
        default = body.is_default or count == 0
        if default:
            await _clear_default(session, user.id)
        row = UserAddress(
            user_id=user.id,
            label=body.label,
            recipient_name=body.recipient_name,
            phone=body.phone,
            province_code=body.province_code,
            ward_code=body.ward_code,
            street_address=body.street_address,
            is_default=default,
        )
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return view(row)


async def update_address(
    session: AsyncSession, user: UserView, address_id: UUID, body: AddressPatch
) -> Address:
    _require_active(user)
    async with session.begin():
        await _lock_user(session, user.id)
        row = await _owned(session, user.id, address_id)
        if body.is_default and not row.is_default:
            await _clear_default(session, user.id)
            row.is_default = True
        for name in body.model_fields_set - {"is_default"}:
            value = getattr(body, name)
            setattr(row, name, value)
        await session.flush()
        await session.refresh(row)
        return view(row)


async def delete_address(session: AsyncSession, user: UserView, address_id: UUID) -> None:
    _require_active(user)
    async with session.begin():
        await _lock_user(session, user.id)
        row = await _owned(session, user.id, address_id)
        was_default = row.is_default
        await session.delete(row)
        await session.flush()
        if was_default:
            # The most recently used of the rest becomes the default, if any is left.
            successor = await session.scalar(_ordered(user.id).limit(1))
            if successor is not None:
                successor.is_default = True
