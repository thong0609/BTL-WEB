"""payOS payment link creation and webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import httpx

from commerce_payment.settings import Settings

PAYOS_FAILURE = "PAYOS_LINK_FAILED"
PAYOS_EXPIRED = "PAYOS_LINK_EXPIRED"


class PayOsError(Exception):
    def __init__(self, code: str, *, status: int | None = None) -> None:
        self.code = code
        self.status = status
        super().__init__(code)

    @property
    def transient(self) -> bool:
        """payOS could not be reached or failed on its side: the same request may work later."""
        if self.code in {"PAYOS_UNAVAILABLE", "PAYOS_INVALID_RESPONSE"}:
            return True
        return self.code == "PAYOS_REJECTED" and (
            self.status is not None and (self.status == 429 or self.status >= 500)
        )


@dataclass(frozen=True, slots=True)
class PayOsLink:
    order_code: int
    payment_link_id: str
    checkout_url: str
    # VietQR (EMV) text the web draws as a QR code; None in stub mode.
    qr_code: str | None


@dataclass(frozen=True, slots=True)
class PayOsWebhookData:
    order_code: int
    amount: int
    reference: str | None
    payment_link_id: str | None


def _hmac_sha256_hex(data: str, checksum_key: str) -> str:
    return hmac.new(checksum_key.encode(), data.encode(), hashlib.sha256).hexdigest()


def _payos_field_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int | float):
        return str(value)
    if value is None or value in ("null", "NULL", "undefined"):
        return ""
    if isinstance(value, list):
        return json.dumps(
            [dict(sorted(item.items())) for item in value if isinstance(item, dict)],
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return str(value)


def signature_data_string(fields: Mapping[str, Any]) -> str:
    """payOS HMAC payload: keys sorted, null/undefined written as empty values (payOS docs)."""
    return "&".join(f"{key}={_payos_field_value(fields[key])}" for key in sorted(fields))


def sign_create_payment_link(
    *,
    order_code: int,
    amount: int,
    description: str,
    return_url: str,
    cancel_url: str,
    checksum_key: str,
) -> str:
    """payOS signs only these five fields when creating a link."""
    payload: dict[str, Any] = {
        "amount": amount,
        "cancelUrl": cancel_url,
        "description": description,
        "orderCode": order_code,
        "returnUrl": return_url,
    }
    return _hmac_sha256_hex(signature_data_string(payload), checksum_key)


def sign_webhook_data(data: Mapping[str, Any], checksum_key: str) -> str:
    return _hmac_sha256_hex(signature_data_string(data), checksum_key)


def verify_webhook_data(body: Mapping[str, Any], checksum_key: str) -> dict[str, Any]:
    """Verify payOS HMAC on body.data; return the data object when valid."""
    signature = body.get("signature")
    if not isinstance(signature, str) or not signature:
        raise PayOsError("INVALID_SIGNATURE")
    data = body.get("data")
    if not isinstance(data, dict):
        raise PayOsError("INVALID_SIGNATURE")
    expected = _hmac_sha256_hex(signature_data_string(data), checksum_key)
    if not hmac.compare_digest(expected, signature):
        raise PayOsError("INVALID_SIGNATURE")
    return data


def parse_webhook_payment(data: Mapping[str, Any]) -> PayOsWebhookData | None:
    try:
        order_code = int(data["orderCode"])
        amount = int(data["amount"])
    except (KeyError, TypeError, ValueError):
        return None
    reference = data.get("reference")
    payment_link_id = data.get("paymentLinkId")
    return PayOsWebhookData(
        order_code=order_code,
        amount=amount,
        reference=str(reference) if reference else None,
        payment_link_id=str(payment_link_id) if payment_link_id else None,
    )


def verify_webhook_signature(body: Mapping[str, Any], checksum_key: str) -> PayOsWebhookData:
    data = verify_webhook_data(body, checksum_key)
    parsed = parse_webhook_payment(data)
    if parsed is None:
        raise PayOsError("INVALID_PAYLOAD")
    return parsed


def payos_description(order_code: int) -> str:
    """Some payOS accounts allow only 9 characters in the transfer description."""
    return f"P{str(order_code)[-8:]}"


def stub_payment_link(order_code: int, payment_id: UUID) -> PayOsLink:
    link_id = f"stub-{payment_id}"
    return PayOsLink(
        order_code=order_code,
        payment_link_id=link_id,
        checkout_url=f"https://pay.payos.vn/web/{link_id}",
        qr_code=None,
    )


async def create_payment_link(
    settings: Settings,
    *,
    order_code: int,
    amount: int,
    payment_id: UUID,
    expires_at: datetime,
    transport: httpx.AsyncBaseTransport | None = None,
) -> PayOsLink:
    if settings.payos_mode == "stub":
        return stub_payment_link(order_code, payment_id)
    if (
        settings.payos_client_id is None
        or settings.payos_api_key is None
        or settings.payos_checksum_key is None
    ):
        raise PayOsError("PAYOS_NOT_CONFIGURED")
    return_url = str(settings.payos_return_url)
    cancel_url = str(settings.payos_cancel_url)
    description = payos_description(order_code)
    signature = sign_create_payment_link(
        order_code=order_code,
        amount=amount,
        description=description,
        return_url=return_url,
        cancel_url=cancel_url,
        checksum_key=settings.payos_checksum_key.get_secret_value(),
    )
    request_body: dict[str, Any] = {
        "orderCode": order_code,
        "amount": amount,
        "description": description,
        "cancelUrl": cancel_url,
        "returnUrl": return_url,
        # payOS stops accepting the transfer at the same moment Payment expires the attempt.
        "expiredAt": int(expires_at.timestamp()),
        "signature": signature,
    }
    headers = {
        "x-client-id": settings.payos_client_id.get_secret_value(),
        "x-api-key": settings.payos_api_key.get_secret_value(),
    }
    url = f"{settings.payos_base_url.rstrip('/')}/v2/payment-requests"
    async with httpx.AsyncClient(
        timeout=settings.http_timeout_seconds, transport=transport, trust_env=False
    ) as client:
        try:
            response = await client.post(url, json=request_body, headers=headers)
        except httpx.RequestError as exc:
            raise PayOsError("PAYOS_UNAVAILABLE") from exc
    if response.status_code >= 400:
        raise PayOsError("PAYOS_REJECTED", status=response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise PayOsError("PAYOS_INVALID_RESPONSE") from exc
    if not isinstance(payload, dict):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    if payload.get("code") != "00":
        raise PayOsError("PAYOS_REJECTED")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    checkout = data.get("checkoutUrl")
    link_id = data.get("paymentLinkId")
    if not isinstance(checkout, str) or not checkout.startswith("https://"):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    if not isinstance(link_id, str):
        raise PayOsError("PAYOS_INVALID_RESPONSE")
    qr = data.get("qrCode")
    return PayOsLink(
        order_code=order_code,
        payment_link_id=link_id,
        checkout_url=checkout,
        qr_code=qr if isinstance(qr, str) and qr else None,
    )
