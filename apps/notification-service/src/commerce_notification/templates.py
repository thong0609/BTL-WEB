"""Order emails in the customer's language. Text that came from people (cancel reasons) is
escaped in HTML."""

from dataclasses import dataclass
from html import escape

from commerce_backend_common.order_events import CustomerLocale, OrderStatusChanged

# Order statuses that send an email. PROCESSING and CANCELLING are steps the customer
# does not need to hear about: they end in one of these within seconds.
EMAIL_STATUSES = frozenset(
    {"AWAITING_CONFIRMATION", "PREPARING", "SHIPPING", "COMPLETED", "CANCELLED", "REJECTED"}
)


@dataclass(frozen=True)
class Wording:
    subject: dict[str, str]
    message: dict[str, str]
    # Machine codes Order puts in `reason`; any other reason was typed by a person.
    reasons: dict[str, str]
    payment: dict[str, str]
    order: str
    total: str
    paid_by: str
    reason: str
    details: str
    button: str


WORDING: dict[CustomerLocale, Wording] = {
    "vi": Wording(
        subject={
            "AWAITING_CONFIRMATION": "Đã nhận đơn hàng {number}",
            "PREPARING": "Đơn hàng {number} đã được xác nhận",
            "SHIPPING": "Đơn hàng {number} đang được giao",
            "COMPLETED": "Đơn hàng {number} đã giao thành công",
            "CANCELLED": "Đơn hàng {number} đã bị hủy",
            "REJECTED": "Đơn hàng {number} không thể thực hiện",
        },
        message={
            "AWAITING_CONFIRMATION": (
                "Cảm ơn bạn đã đặt hàng. Shop sẽ xác nhận đơn trong thời gian sớm nhất."
            ),
            "PREPARING": "Shop đã xác nhận đơn và đang chuẩn bị hàng cho bạn.",
            "SHIPPING": ("Đơn hàng đã được giao cho đơn vị vận chuyển và đang trên đường đến bạn."),
            "COMPLETED": "Đơn hàng đã được giao thành công. Cảm ơn bạn đã mua sắm tại shop.",
            "CANCELLED": "Đơn hàng của bạn đã được hủy.",
            "REJECTED": "Rất tiếc, shop không thể thực hiện đơn hàng này.",
        },
        reasons={
            "INSUFFICIENT_STOCK": "Một số sản phẩm không còn đủ hàng.",
            "PRODUCT_NOT_STOCKED": "Một số sản phẩm hiện không được bán.",
            "PAYMENT_FAILED": "Thanh toán không thành công.",
        },
        payment={
            "COD": "Thanh toán khi nhận hàng (COD)",
            "SIMULATED": "Thanh toán trực tuyến",
            "PAYOS": "Chuyển khoản qua payOS (QR)",
        },
        order="Mã đơn",
        total="Tổng tiền",
        paid_by="Thanh toán",
        reason="Lý do",
        details="Xem chi tiết đơn hàng",
        button="Xem đơn hàng",
    ),
    "en": Wording(
        subject={
            "AWAITING_CONFIRMATION": "We received order {number}",
            "PREPARING": "Order {number} is confirmed",
            "SHIPPING": "Order {number} is on its way",
            "COMPLETED": "Order {number} was delivered",
            "CANCELLED": "Order {number} was cancelled",
            "REJECTED": "Order {number} could not be fulfilled",
        },
        message={
            "AWAITING_CONFIRMATION": (
                "Thank you for your order. The shop will confirm it as soon as possible."
            ),
            "PREPARING": "The shop confirmed your order and is preparing it.",
            "SHIPPING": "Your order is with the carrier and on its way to you.",
            "COMPLETED": "Your order was delivered. Thank you for shopping with us.",
            "CANCELLED": "Your order was cancelled.",
            "REJECTED": "Sorry, the shop could not fulfil this order.",
        },
        reasons={
            "INSUFFICIENT_STOCK": "Some products are no longer in stock.",
            "PRODUCT_NOT_STOCKED": "Some products are not on sale right now.",
            "PAYMENT_FAILED": "The payment did not go through.",
        },
        payment={
            "COD": "Cash on delivery (COD)",
            "SIMULATED": "Online payment",
            "PAYOS": "Bank transfer via payOS (QR)",
        },
        order="Order",
        total="Total",
        paid_by="Payment",
        reason="Reason",
        details="See the order",
        button="View order",
    ),
}


@dataclass(frozen=True)
class Email:
    subject: str
    text: str
    html: str


def format_vnd(amount: str, locale: CustomerLocale = "vi") -> str:
    """VND written the way each language writes numbers: "1.234.567 ₫" or "₫1,234,567"."""
    grouped = f"{int(amount):,}"
    return grouped.replace(",", ".") + " ₫" if locale == "vi" else "₫" + grouped


def render(event: OrderStatusChanged, web_base_url: str) -> Email:
    status = event.to_status
    if status not in EMAIL_STATUSES:
        raise ValueError("This status sends no email")
    locale = event.locale
    words = WORDING[locale]
    number = event.order_number
    subject = words.subject[status].format(number=number)
    message = words.message[status]
    total = format_vnd(event.total_amount, locale)
    payment = words.payment[event.payment_method]
    link = f"{web_base_url.rstrip('/')}/orders/{event.order_id}"
    reason = None
    if event.reason and status in {"CANCELLED", "REJECTED"}:
        reason = words.reasons.get(event.reason, event.reason)

    lines = [message, ""]
    lines.append(f"{words.order}: {number}")
    lines.append(f"{words.total}: {total}")
    lines.append(f"{words.paid_by}: {payment}")
    if reason:
        lines.append(f"{words.reason}: {reason}")
    lines += ["", f"{words.details}: {link}"]
    text = "\n".join(lines) + "\n"

    rows = [(words.order, number), (words.total, total), (words.paid_by, payment)]
    if reason:
        rows.append((words.reason, reason))
    table = "".join(
        f'<tr><td style="padding:4px 16px 4px 0;color:#626a74">{escape(k)}</td>'
        f'<td style="padding:4px 0;color:#1e2329"><strong>{escape(v)}</strong></td></tr>'
        for k, v in rows
    )
    html = (
        f'<!DOCTYPE html><html lang="{locale}"><body style="margin:0;background:#f5f6f7;'
        'font-family:Arial,Helvetica,sans-serif">'
        '<div style="max-width:520px;margin:0 auto;padding:24px">'
        '<div style="background:#fff;border:1px solid #d9dde2;border-radius:10px;padding:24px">'
        f'<h1 style="margin:0 0 12px;font-size:20px;color:#1e2329">{escape(subject)}</h1>'
        f'<p style="margin:0 0 16px;color:#49515b;line-height:1.5">{escape(message)}</p>'
        f'<table style="border-collapse:collapse;font-size:14px">{table}</table>'
        f'<p style="margin:24px 0 0"><a href="{escape(link)}" style="display:inline-block;'
        "background:#2450d6;color:#fff;text-decoration:none;padding:10px 16px;"
        f'border-radius:8px;font-weight:bold">{escape(words.button)}</a></p>'
        "</div></div></body></html>"
    )
    return Email(subject, text, html)
