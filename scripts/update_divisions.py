"""Rebuild the list of Vietnam's provinces and wards (two levels since 1 July 2025).

Writes the same compact JSON to the two places that read it:
- packages/backend-common/.../data/vn_divisions.json  (Order and Identity check codes with it)
- apps/web/public/data/vn-divisions.json               (the address picker loads it)

Source: the open dataset at provinces.open-api.vn, API v2 (units after the 2025 merger),
which uses the official GSO unit codes. Dry run by default; --apply writes.

    python scripts/update_divisions.py                    # download and compare
    python scripts/update_divisions.py --apply            # download and write
    python scripts/update_divisions.py --from-file x.json --apply
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://provinces.open-api.vn/api/v2/?depth=2"
TARGETS = [
    ROOT / "packages/backend-common/src/commerce_backend_common/data/vn_divisions.json",
    ROOT / "apps/web/public/data/vn-divisions.json",
]
# What the 2025 merger produced; a different count means the source changed shape or is wrong.
EXPECTED_PROVINCES = 34
EXPECTED_WARDS_RANGE = (3000, 3600)


def convert(raw: Any, retrieved: str) -> dict[str, Any]:
    if not isinstance(raw, list):
        raise ValueError("The source is not a list of provinces")
    provinces = []
    seen_wards: set[str] = set()
    for province in raw:
        code = f"{int(province['code']):02d}"
        name = str(province["name"]).strip()
        wards = []
        for ward in province["wards"]:
            ward_code = f"{int(ward['code']):05d}"
            if ward_code in seen_wards:
                raise ValueError(f"Ward code {ward_code} appears twice")
            seen_wards.add(ward_code)
            wards.append([ward_code, str(ward["name"]).strip()])
        if not name or not wards:
            raise ValueError(f"Province {code} has no name or no wards")
        wards.sort(key=lambda w: w[0])
        provinces.append({"code": code, "name": name, "wards": wards})
    provinces.sort(key=lambda p: p["code"])
    if len(provinces) != EXPECTED_PROVINCES or len({p["code"] for p in provinces}) != len(
        provinces
    ):
        raise ValueError(f"Expected {EXPECTED_PROVINCES} distinct provinces, got {len(provinces)}")
    low, high = EXPECTED_WARDS_RANGE
    if not low <= len(seen_wards) <= high:
        raise ValueError(f"Unexpected number of wards: {len(seen_wards)}")
    return {
        "source": "provinces.open-api.vn API v2 (đơn vị hành chính từ 1/7/2025, mã GSO)",
        "retrieved": retrieved,
        "provinces": provinces,
    }


def render(data: dict[str, Any]) -> str:
    # One province per line: small, and a diff shows which province changed.
    lines = ",\n".join(
        json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["provinces"]
    )
    head = json.dumps(
        {"source": data["source"], "retrieved": data["retrieved"]}, ensure_ascii=False
    )
    return head[:-1] + ',"provinces":[\n' + lines + "\n]}\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="Write the files")
    parser.add_argument("--from-file", type=Path, help="Use a downloaded copy of the source")
    args = parser.parse_args(argv)
    if args.from_file:
        raw = json.loads(args.from_file.read_text(encoding="utf-8"))
    else:
        response = httpx.get(SOURCE, timeout=60, headers={"User-Agent": "commerce-divisions"})
        response.raise_for_status()
        raw = response.json()
    data = convert(raw, datetime.now(UTC).date().isoformat())
    text = render(data)
    wards = sum(len(p["wards"]) for p in data["provinces"])
    print(f"{len(data['provinces'])} provinces, {wards} wards")
    for target in TARGETS:
        old = target.read_text(encoding="utf-8") if target.is_file() else None
        same = old is not None and json.loads(old)["provinces"] == data["provinces"]
        state = "unchanged" if same else ("would update" if not args.apply else "updated")
        if args.apply and not same:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        print(f"{target.relative_to(ROOT)}: {state}")
    if not args.apply:
        print("Dry run: nothing was written. Add --apply to write.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
