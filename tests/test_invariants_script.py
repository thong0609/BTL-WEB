"""Unit tests for post-demo database invariant checker script."""

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import check_invariants  # noqa: E402


def valid_snapshot() -> dict[str, list[dict[str, Any]]]:
    return {
        "stock_items": [
            {"product_id": "p1", "on_hand_quantity": 10, "reserved_quantity": 2},
            {"product_id": "p2", "on_hand_quantity": 5, "reserved_quantity": 0},
        ],
        "reservations": [
            {
                "id": "r1",
                "order_id": "o1",
                "status": "RESERVED",
                "released_at": None,
                "committed_at": None,
            },
            {
                "id": "r2",
                "order_id": "o2",
                "status": "RELEASED",
                "released_at": "2026-12-20T00:00:00Z",
                "committed_at": None,
            },
        ],
        "reservation_items": [
            {"reservation_id": "r1", "product_id": "p1", "quantity": 2},
            {"reservation_id": "r2", "product_id": "p2", "quantity": 1},
        ],
        "products": [
            {
                "id": "p1",
                "sku": "KB-01",
                "slug": "ban-phim-01",
                "price_amount": 1_000_000,
                "compare_at_price_amount": 1_200_000,
            }
        ],
        "orders": [
            {
                "id": "o1",
                "status": "COMPLETED",
                "payment_status": "SUCCEEDED",
                "subtotal_amount": 2_000_000,
                "discount_amount": 100_000,
                "shipping_fee_amount": 30_000,
                "total_amount": 1_930_000,
            },
            {
                "id": "o2",
                "status": "CANCELLED",
                "payment_status": "CANCELLED",
                "subtotal_amount": 500_000,
                "discount_amount": 0,
                "shipping_fee_amount": 30_000,
                "total_amount": 530_000,
            },
        ],
        "order_items": [
            {"order_id": "o1", "line_total_amount": 2_000_000},
            {"order_id": "o2", "line_total_amount": 500_000},
        ],
        "payment_attempts": [
            {"id": "pay1", "order_id": "o1", "status": "SUCCEEDED"},
            {"id": "pay2", "order_id": "o2", "status": "CANCELLED"},
        ],
        "refund_attempts": [],
    }


def test_clean_snapshot_passes_all_nine_invariants() -> None:
    results = check_invariants.evaluate_snapshot(valid_snapshot())
    assert len(results) == len(check_invariants.CHECKS) == 9
    assert all(r.passed and r.violation_count == 0 for r in results)


def test_every_invariant_detects_targeted_violations() -> None:
    snap = valid_snapshot()
    # INV-01 & INV-02: reserved exceeds on_hand and disagrees with reservation_items
    snap["stock_items"][0]["reserved_quantity"] = 11
    # INV-03: reservation both released and committed
    snap["reservations"][1]["committed_at"] = "2026-12-20T01:00:00Z"
    # CAT-01: compare_at_price not above price_amount
    snap["products"][0]["compare_at_price_amount"] = 900_000
    # ORD-01: total does not match subtotal - discount + shipping
    snap["orders"][0]["total_amount"] = 999
    # ORD-02: COMPLETED order without SUCCEEDED payment
    snap["orders"][0]["payment_status"] = "PENDING"
    # PAY-01: duplicate payment for same order and duplicate refund for same payment
    snap["payment_attempts"].append({"id": "pay1-dup", "order_id": "o1", "status": "FAILED"})
    snap["refund_attempts"].extend(
        [
            {"id": "ref1", "payment_id": "pay1", "status": "SUCCEEDED"},
            {"id": "ref2", "payment_id": "pay1", "status": "PENDING"},
        ]
    )
    # X-01 & X-02: CANCELLED order still has RESERVED stock and unsettled payment
    snap["reservations"].append(
        {
            "id": "r3",
            "order_id": "o2",
            "status": "RESERVED",
            "released_at": None,
            "committed_at": None,
        }
    )
    snap["payment_attempts"][1]["status"] = "REFUND_PENDING"

    by_code = {r.code: r for r in check_invariants.evaluate_snapshot(snap)}
    expected_codes = (
        "INV-01",
        "INV-02",
        "INV-03",
        "CAT-01",
        "ORD-01",
        "ORD-02",
        "PAY-01",
        "X-01",
        "X-02",
    )
    for code in expected_codes:
        assert not by_code[code].passed, code
        assert by_code[code].violation_count >= 1, code


def test_cli_list_mode_succeeds_without_database(capsys: Any) -> None:
    assert check_invariants.main(["--list"]) == 0
    output = capsys.readouterr().out
    assert "INV-01" in output and "X-02" in output
