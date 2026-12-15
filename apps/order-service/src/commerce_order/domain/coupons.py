"""Coupon rules that need no database: code format and the discount a coupon gives."""

import re
from dataclasses import dataclass

COUPON_CODE = re.compile(r"[A-Z0-9][A-Z0-9_-]{2,31}")


def normalize_code(value: str) -> str:
    """Codes are typed by hand: case and surrounding spaces do not matter."""
    code = value.strip().upper()
    if COUPON_CODE.fullmatch(code) is None:
        raise ValueError("A coupon code has 3 to 32 letters, digits, '-' or '_'")
    return code


@dataclass(frozen=True)
class DiscountRule:
    percent_off: int | None
    amount_off: int | None
    max_discount_amount: int | None


def discount_for(rule: DiscountRule, subtotal_amount: int) -> int:
    """Whole VND, rounded down, capped by the coupon's maximum and by the subtotal itself."""
    if rule.percent_off is not None:
        discount = subtotal_amount * rule.percent_off // 100
        if rule.max_discount_amount is not None:
            discount = min(discount, rule.max_discount_amount)
    elif rule.amount_off is not None:
        discount = rule.amount_off
    else:
        raise ValueError("A coupon gives either a percentage or an amount off")
    return max(0, min(discount, subtotal_amount))
