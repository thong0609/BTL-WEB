"""Shipping fee by zone (DEC-24): the shop's province, its region, or another region.

Free shipping applies from a subtotal (goods only, before any coupon), so a coupon never changes
the fee. Without a province the quote shows the fee of the farthest zone.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

Region = Literal["NORTH", "CENTRAL", "SOUTH"]

_NORTH = "01 04 08 11 12 14 15 19 20 22 24 25 31 33 37"
_CENTRAL = "38 40 42 44 46 48 51 52 56 66 68"
_SOUTH = "75 79 80 82 86 91 92 96"
# The 34 provinces since 1 July 2025, by the three regions carriers price by.
REGIONS: dict[str, Region] = {
    **dict.fromkeys(_NORTH.split(), "NORTH"),
    **dict.fromkeys(_CENTRAL.split(), "CENTRAL"),
    **dict.fromkeys(_SOUTH.split(), "SOUTH"),
}


class ShippingZone(StrEnum):
    SAME_PROVINCE = "SAME_PROVINCE"
    SAME_REGION = "SAME_REGION"
    OTHER_REGION = "OTHER_REGION"


@dataclass(frozen=True)
class ShippingPolicy:
    origin_province: str
    same_province_fee: int
    same_region_fee: int
    other_region_fee: int
    free_from_subtotal: int | None = None

    def __post_init__(self) -> None:
        if self.origin_province not in REGIONS:
            raise ValueError("The shop's province is not one of the 34 provinces")

    def zone(self, province_code: str | None) -> ShippingZone | None:
        if province_code is None:
            return None
        if province_code not in REGIONS:
            raise ValueError("Unknown province")
        if province_code == self.origin_province:
            return ShippingZone.SAME_PROVINCE
        if REGIONS[province_code] == REGIONS[self.origin_province]:
            return ShippingZone.SAME_REGION
        return ShippingZone.OTHER_REGION

    def fee(self, province_code: str | None, subtotal_amount: int) -> int:
        if self.free_from_subtotal is not None and subtotal_amount >= self.free_from_subtotal:
            return 0
        zone = self.zone(province_code)
        if zone is ShippingZone.SAME_PROVINCE:
            return self.same_province_fee
        if zone is ShippingZone.SAME_REGION:
            return self.same_region_fee
        if zone is ShippingZone.OTHER_REGION:
            return self.other_region_fee
        # No province yet: the highest fee, so choosing one never raises it.
        return max(self.same_province_fee, self.same_region_fee, self.other_region_fee)
