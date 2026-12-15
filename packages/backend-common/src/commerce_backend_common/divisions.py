"""Vietnam's provinces and wards (two levels since 1 July 2025), keyed by GSO unit code.

The data file is rebuilt by scripts/update_divisions.py; the web app serves an identical copy.
Province codes have two digits ("79"), ward codes five ("26734").
"""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DATA_FILE = Path(__file__).with_name("data") / "vn_divisions.json"


@dataclass(frozen=True)
class Province:
    code: str
    name: str
    wards: dict[str, str]


@dataclass(frozen=True)
class Place:
    province_code: str
    province_name: str
    ward_code: str
    ward_name: str


@cache
def provinces() -> dict[str, Province]:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {
        p["code"]: Province(p["code"], p["name"], {code: name for code, name in p["wards"]})
        for p in data["provinces"]
    }


def place(province_code: str, ward_code: str) -> Place | None:
    """None unless the ward exists and belongs to that province."""
    province = provinces().get(province_code)
    if province is None:
        return None
    ward = province.wards.get(ward_code)
    if ward is None:
        return None
    return Place(province.code, province.name, ward_code, ward)


def full_address(street: str, found: Place) -> str:
    """How the address is written on an order: street, ward, province."""
    return f"{street}, {found.ward_name}, {found.province_name}"
