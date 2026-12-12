"""payOS payment link creation and webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Mapping
from uuid import UUID

import httpx

from commerce_payment.settings import Settings

PAYOS_FAILURE = "PAYOS_LINK_FAILED"


class PayOsError(Exception):
    def __init__(self, code: str, *, status: int | None = None) -> None:
        self.code = code
        self.status = status
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class PayOsLink:
    order_code: int
    payment_link_id: str
    checkout_url: str
    qr_code: str | None
    account_number: str | None
    account_name: str | None
    description: str


@dataclass(frozen=True, slots=True)
class PayOsWebhookData:
    order_code: int
    amount: int
    description: str
    reference: str | None
    payment_link_id: str | None


def _hmac_sha256_hex(data: str, checksum_key: str) -> str:
    return hmac.new(checksum_key.encode(), data.encode(), hashlib.sha256).hexdigest()


def signature_data_string(fields: Mapping[str, Any]) -> str:
    """Build payOS signing payload: keys sorted alphabetically, key=value joined by &."""
    parts: list[str] = []
    for key in sorted(fields):
        value = fields[key]
        if value is None:
            continue
        parts.append(f"{key}={value}")
    return "&".join(parts)


def sign_create_payment_link(
    *,
    order_code: int,
    amount: int,
    description: str,
    return_url: str,
    cancel_url: str,
    checksum_key: str,
    expired_at: int | None = None,
) -> str:
    payload: dict[str, Any] = {
        "amount": amount,
        "cancelUrl": cancel_url,
        "description": description,
        "orderCode": order_code,
        "returnUrl": return_url,
    }
    if expired_at is not None:
        payload["expiredAt"] = expired_at
    return _hmac_sha256_hex(signature_data_string(payload), checksum_key)


def sign_webhook_data(data: Mapping[str, Any], checksum_key: str) -> str:
    return _hmac_sha256_hex(signature_data_string(data), checksum_key)


def verify_webhook_signature(body: Mapping[str, Any], checksum_key: str) -> PayOsWebhookData:
    signature = body.get("signature")
    if not isinstance(signature, str) or not signature:
        raise PayOsError("INVALID_SIGNATURE")
    data = body.get("data")
    if not isinstance(data, dict):
        raise PayOsError("INVALID_SIGNATURE")
    expected = _hmac_sha256_hex(signature_data_string(data), checksum_key)
    if not hmac.compare_digest(expected, signature):
        raise PayOsError("INVALID_SIGNATURE")
    try:
        order_code = int(data["orderCode"])
        amount = int(data["amount"])
        description = str(data["description"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PayOsError("INVALID_PAYLOAD") from exc
    reference = data.get("reference")
    payment_link_id = data.get("paymentLinkId")
    return PayOsWebhookData(
        order_code=order_code,
        amount=amount,
        description=description,
        reference=str(reference) if reference is not None else None,
        payment_link_id=str(payment_link_id) if payment_link_id is not None else None,
    )


def payos_description(order_id: UUID, order_code: int) -> str:
    """payOS limits transfer description length on some accounts (often 9 chars)."""
    tail = str(order_code)[-8:]
    return f"P{tail}"[:25]


def stub_payment_link(order_code: int, payment_id: UUID, amount: int, order_id: UUID) -> PayOsLink:
    link_id = f"stub-{payment_id}"
    return PayOsLink(
        order_code=order_code,
        payment_link_id=link_id,
        checkout_url=f"https://pay.payos.vn/web/{link_id}",
        qr_code=None,
        account_number="000000000000",
        account_name="STUB PAYOS",
        description=payos_description(order_id, order_code),
    )


async def create_payment_link(
    settings: Settings,
    *,
    order_code: int,
    amount: int,
    order_id: UUID,
    payment_id: UUID,
    transport: httpx.AsyncBaseTransport | None = None,
) -> PayOsLink:
    if settings.payos_mode == "stub":
        return stub_payment_link(order_code, payment_id, amount, order_id)
    client_id = settings.payos_client_id.get_secret_value() if settings.payos_client_id else ""
    api_key = settings.payos_api_key.get_secret_value() if settings.payos_api_key else ""
    checksum = settings.payos_checksum_key.get_secret_value() if settings.payos_checksum_key else ""
    if not client_id or not api_key or not checksum:
        raise PayOsError("PAYOS_NOT_CONFIGURED")
    return_url = str(settings.payos_return_url)
    cancel_url = str(settings.payos_cancel_url)
    description = payos_description(order_id, order_code)
    expired_at = settings.payos_link_ttl_seconds
    expired_unix = None
    if expired_at is not None and expired_at > 0:
        import time

        expired_unix = int(time.time()) + expired_at
    signature = sign_create_payment_link(
        order_code=order_code,
        amount=amount,
        description=description,
        return_url=return_url,
        cancel_url=cancel_url,
        checksum_key=checksum,
        expired_at=expired_unix,
    )
    request_body: dict[str, Any] = {
        "orderCode": order_code,
        "amount": amount,
        "description": description,
        "cancelUrl": cancel_url,
        "returnUrl": return_url,
        "signature": signature,
    }
    if expired_unix is not None:
        request_body["expiredAt"] = expired_unix
    headers = {"x-client-id": client_id, "x-api-key": api_key}
    url = f"{settings.payos_base_url.rstrip('/')}/v2/payment-requests"
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, transport=transport) as client:
        try:
            response = await client.post(url, json=request_body, headers=headers)
        except httpx.RequestError as exc:
            raise PayOsError("PAYOS_UNAVAILABLE") from exc
    if response.status_code >= 400:
        raise PayOsError("PAYOS_REJECTED", status=response.status_code)
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise PayOsError("PAYOS_INVALID_RESPONSE") from exc
    if payload.get("code") != "00":
        raise PayOsError("PAYOS_REJECTED")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    checkout = data.get("checkoutUrl")
    link_id = data.get("paymentLinkId")
    if not isinstance(checkout, str) or not isinstance(link_id, str):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    qr = data.get("qrCode")
    return PayOsLink(
        order_code=order_code,
        payment_link_id=link_id,
        checkout_url=checkout,
        qr_code=str(qr) if qr is not None else None,
        account_number=str(data["accountNumber"]) if data.get("accountNumber") else None,
        account_name=str(data["accountName"]) if data.get("accountName") else None,
        description=description,
    )