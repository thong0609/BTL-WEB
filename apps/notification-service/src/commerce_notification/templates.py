"""Vietnamese order emails. Text that came from people (cancel reasons) is escaped in HTML."""

from dataclasses import dataclass
from html import escape

from commerce_backend_common.order_events import OrderStatusChanged

# Order statuses that send an email. PROCESSING and CANCELLING are steps the customer
# does not need to hear about: they end in one of these within seconds.
EMAIL_STATUSES = frozenset(
    {"AWAITING_CONFIRMATION", "PREPARING", "SHIPPING", "COMPLETED", "CANCELLED", "REJECTED"}
)

_SUBJECT = {
    "AWAITING_CONFIRMATION": "Đã nhận đơn hàng {number}",
    "PREPARING": "Đơn hàng {number} đã được xác nhận",
    "SHIPPING": "Đơn hàng {number} đang được giao",
    "COMPLETED": "Đơn hàng {number} đã giao thành công",
    "CANCELLED": "Đơn hàng {number} đã bị hủy",
    "REJECTED": "Đơn hàng {number} không thể thực hiện",
}
_MESSAGE = {
    "AWAITING_CONFIRMATION": (
        "Cảm ơn bạn đã đặt hàng. Shop sẽ xác nhận đơn trong thời gian sớm nhất."
    ),
    "PREPARING": "Shop đã xác nhận đơn và đang chuẩn bị hàng cho bạn.",
    "SHIPPING": "Đơn hàng đã được giao cho đơn vị vận chuyển và đang trên đường đến bạn.",
    "COMPLETED": "Đơn hàng đã được giao thành công. Cảm ơn bạn đã mua sắm tại shop.",
    "CANCELLED": "Đơn hàng của bạn đã được hủy.",
    "REJECTED": "Rất tiếc, shop không thể thực hiện đơn hàng này.",
}
# Machine codes Order puts in `reason`; any other reason was typed by a person.
_REASON_CODES = {
    "INSUFFICIENT_STOCK": "Một số sản phẩm không còn đủ hàng.",
    "PRODUCT_NOT_STOCKED": "Một số sản phẩm hiện không được bán.",
    "PAYMENT_FAILED": "Thanh toán không thành công.",
}
_PAYMENT = {"COD": "Thanh toán khi nhận hàng (COD)", "SIMULATED": "Thanh toán trực tuyến"}


@dataclass(frozen=True)
class Email:
    subject: str
    text: str
    html: str


def format_vnd(amount: str) -> str:
    return f"{int(amount):,}".replace(",", ".") + " ₫"


def render(event: OrderStatusChanged, web_base_url: str) -> Email:
    status = event.to_status
    if status not in EMAIL_STATUSES:
        raise ValueError("This status sends no email")
    number = event.order_number
    link = f"{web_base_url.rstrip('/')}/orders/{event.order_id}"
    reason = None
    if event.reason and status in {"CANCELLED", "REJECTED"}:
        reason = _REASON_CODES.get(event.reason, event.reason)

    lines = [_MESSAGE[status], ""]
    lines.append(f"Mã đơn: {number}")
    lines.append(f"Tổng tiền: {format_vnd(event.total_amount)}")
    lines.append(f"Thanh toán: {_PAYMENT[event.payment_method]}")
    if reason:
        lines.append(f"Lý do: {reason}")
    lines += ["", f"Xem chi tiết đơn hàng: {link}"]
    text = "\n".join(lines) + "\n"

    rows = [
        ("Mã đơn", number),
        ("Tổng tiền", format_vnd(event.total_amount)),
        ("Thanh toán", _PAYMENT[event.payment_method]),
    ]
    if reason:
        rows.append(("Lý do", reason))
    table = "".join(
        f'<tr><td style="padding:4px 16px 4px 0;color:#626a74">{escape(k)}</td>'
        f'<td style="padding:4px 0;color:#1e2329"><strong>{escape(v)}</strong></td></tr>'
        for k, v in rows
    )
    html = (
        '<!DOCTYPE html><html lang="vi"><body style="margin:0;background:#f5f6f7;'
        'font-family:Arial,Helvetica,sans-serif">'
        '<div style="max-width:520px;margin:0 auto;padding:24px">'
        '<div style="background:#fff;border:1px solid #d9dde2;border-radius:10px;padding:24px">'
        f'<h1 style="margin:0 0 12px;font-size:20px;color:#1e2329">'
        f"{escape(_SUBJECT[status].format(number=number))}</h1>"
        f'<p style="margin:0 0 16px;color:#49515b;line-height:1.5">{escape(_MESSAGE[status])}</p>'
        f'<table style="border-collapse:collapse;font-size:14px">{table}</table>'
        f'<p style="margin:24px 0 0"><a href="{escape(link)}" style="display:inline-block;'
        "background:#2450d6;color:#fff;text-decoration:none;padding:10px 16px;"
        'border-radius:8px;font-weight:bold">Xem đơn hàng</a></p>'
        "</div></div></body></html>"
    )
    return Email(_SUBJECT[status].format(number=number), text, html)
