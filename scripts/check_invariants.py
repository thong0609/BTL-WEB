"""Post-demo database invariant checker matching Section 4 of KE-HOACH-KIEM-THU.md.

Runs read-only SQL checks across commerce schemas (catalog, inventory, orders, payments)
or evaluates an in-memory snapshot during unit tests. Never prints database credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class InvariantCheck:
    code: str
    scope: str
    description: str
    sql: str


@dataclass(frozen=True)
class InvariantResult:
    code: str
    scope: str
    description: str
    violation_count: int
    passed: bool


CHECKS: tuple[InvariantCheck, ...] = (
    InvariantCheck(
        code="INV-01",
        scope="commerce_inventory",
        description="0 <= reserved_quantity <= on_hand_quantity on stock_items",
        sql=(
            "SELECT COUNT(*) FROM commerce_inventory.stock_items "
            "WHERE on_hand_quantity < 0 OR reserved_quantity < 0 "
            "OR reserved_quantity > on_hand_quantity"
        ),
    ),
    InvariantCheck(
        code="INV-02",
        scope="commerce_inventory",
        description="Sum of RESERVED reservation_items matches stock_items.reserved_quantity",
        sql=(
            "SELECT COUNT(*) FROM ("
            "  SELECT s.product_id, s.reserved_quantity, "
            "    COALESCE(SUM(CASE WHEN r.status = 'RESERVED' THEN ri.quantity ELSE 0 END), 0) "
            "    AS active_reserved "
            "  FROM commerce_inventory.stock_items s "
            "  LEFT JOIN commerce_inventory.reservation_items ri ON ri.product_id = s.product_id "
            "  LEFT JOIN commerce_inventory.reservations r ON r.id = ri.reservation_id "
            "  GROUP BY s.product_id, s.reserved_quantity "
            "  HAVING s.reserved_quantity <> "
            "    COALESCE(SUM(CASE WHEN r.status = 'RESERVED' THEN ri.quantity ELSE 0 END), 0)"
            ") mismatched"
        ),
    ),
    InvariantCheck(
        code="INV-03",
        scope="commerce_inventory",
        description="No reservation is both released and committed",
        sql=(
            "SELECT COUNT(*) FROM commerce_inventory.reservations "
            "WHERE released_at IS NOT NULL AND committed_at IS NOT NULL"
        ),
    ),
    InvariantCheck(
        code="CAT-01",
        scope="commerce_catalog",
        description="Product prices are non-negative and compare_at_price exceeds price_amount",
        sql=(
            "SELECT COUNT(*) FROM commerce_catalog.products "
            "WHERE price_amount < 0 "
            "OR (compare_at_price_amount IS NOT NULL AND compare_at_price_amount <= price_amount) "
            "OR length(trim(sku)) = 0 OR length(trim(slug)) = 0"
        ),
    ),
    InvariantCheck(
        code="ORD-01",
        scope="commerce_orders",
        description=(
            "Order subtotal equals sum of line totals and total = subtotal - discount + fee"
        ),
        sql=(
            "SELECT COUNT(*) FROM ("
            "  SELECT o.id, o.subtotal_amount, o.discount_amount, o.shipping_fee_amount, "
            "    o.total_amount, COALESCE(SUM(oi.line_total_amount), 0) AS items_sum "
            "  FROM commerce_orders.orders o "
            "  LEFT JOIN commerce_orders.order_items oi ON oi.order_id = o.id "
            "  GROUP BY o.id "
            "  HAVING o.subtotal_amount <> COALESCE(SUM(oi.line_total_amount), 0) "
            "    OR o.discount_amount < 0 OR o.discount_amount > o.subtotal_amount "
            "    OR o.total_amount <> ("
            "      o.subtotal_amount - o.discount_amount + o.shipping_fee_amount"
            "    )"
            ") invalid_orders"
        ),
    ),
    InvariantCheck(
        code="ORD-02",
        scope="commerce_orders",
        description="Every COMPLETED order has payment_status = SUCCEEDED",
        sql=(
            "SELECT COUNT(*) FROM commerce_orders.orders "
            "WHERE status = 'COMPLETED' AND COALESCE(payment_status, '') <> 'SUCCEEDED'"
        ),
    ),
    InvariantCheck(
        code="PAY-01",
        scope="commerce_payments",
        description="At most one payment per order and at most one refund per payment",
        sql=(
            "SELECT ("
            "  SELECT COUNT(*) FROM ("
            "    SELECT order_id FROM commerce_payments.payment_attempts "
            "    GROUP BY order_id HAVING COUNT(*) > 1"
            "  ) dup_pay"
            ") + ("
            "  SELECT COUNT(*) FROM ("
            "    SELECT payment_id FROM commerce_payments.refund_attempts "
            "    GROUP BY payment_id HAVING COUNT(*) > 1"
            "  ) dup_ref"
            ")"
        ),
    ),
    InvariantCheck(
        code="X-01",
        scope="cross_schema",
        description="No CANCELLED order still holds a RESERVED inventory reservation",
        sql=(
            "SELECT COUNT(*) FROM commerce_orders.orders o "
            "JOIN commerce_inventory.reservations r ON r.order_id = o.id "
            "WHERE o.status = 'CANCELLED' AND r.status = 'RESERVED'"
        ),
    ),
    InvariantCheck(
        code="X-02",
        scope="cross_schema",
        description="No CANCELLED order retains an unsettled payment obligation",
        sql=(
            "SELECT COUNT(*) FROM commerce_orders.orders o "
            "JOIN commerce_payments.payment_attempts p ON p.order_id = o.id "
            "WHERE o.status = 'CANCELLED' "
            "AND p.status IN ('PENDING', 'AWAITING_COLLECTION', 'REFUND_PENDING')"
        ),
    ),
)


def evaluate_snapshot(snapshot: Mapping[str, Sequence[Mapping[str, Any]]]) -> list[InvariantResult]:
    """Evaluate all system invariants against an in-memory multi-table snapshot."""
    stock_items = snapshot.get("stock_items", ())
    reservations = snapshot.get("reservations", ())
    reservation_items = snapshot.get("reservation_items", ())
    products = snapshot.get("products", ())
    orders = snapshot.get("orders", ())
    order_items = snapshot.get("order_items", ())
    payments = snapshot.get("payment_attempts", ())
    refunds = snapshot.get("refund_attempts", ())

    inv01 = sum(
        1
        for s in stock_items
        if s["on_hand_quantity"] < 0
        or s["reserved_quantity"] < 0
        or s["reserved_quantity"] > s["on_hand_quantity"]
    )

    reserved_ids = {r["id"] for r in reservations if r["status"] == "RESERVED"}
    active_by_product: dict[Any, int] = defaultdict(int)
    for item in reservation_items:
        if item["reservation_id"] in reserved_ids:
            active_by_product[item["product_id"]] += item["quantity"]
    inv02 = sum(
        1
        for s in stock_items
        if s["reserved_quantity"] != active_by_product.get(s["product_id"], 0)
    )

    inv03 = sum(
        1
        for r in reservations
        if r.get("released_at") is not None and r.get("committed_at") is not None
    )

    cat01 = sum(
        1
        for p in products
        if p["price_amount"] < 0
        or (
            p.get("compare_at_price_amount") is not None
            and p["compare_at_price_amount"] <= p["price_amount"]
        )
        or not str(p.get("sku", "")).strip()
        or not str(p.get("slug", "")).strip()
    )

    items_sum_by_order: dict[Any, int] = defaultdict(int)
    for oi in order_items:
        items_sum_by_order[oi["order_id"]] += oi["line_total_amount"]
    ord01 = sum(
        1
        for o in orders
        if o["subtotal_amount"] != items_sum_by_order.get(o["id"], 0)
        or o["discount_amount"] < 0
        or o["discount_amount"] > o["subtotal_amount"]
        or o["total_amount"]
        != (o["subtotal_amount"] - o["discount_amount"] + o["shipping_fee_amount"])
    )

    ord02 = sum(
        1 for o in orders if o["status"] == "COMPLETED" and o.get("payment_status") != "SUCCEEDED"
    )

    pay_by_order: dict[Any, int] = defaultdict(int)
    for p in payments:
        pay_by_order[p["order_id"]] += 1
    ref_by_pay: dict[Any, int] = defaultdict(int)
    for rf in refunds:
        ref_by_pay[rf["payment_id"]] += 1
    pay01 = sum(1 for c in pay_by_order.values() if c > 1) + sum(
        1 for c in ref_by_pay.values() if c > 1
    )

    cancelled_orders = {o["id"] for o in orders if o["status"] == "CANCELLED"}
    x01 = sum(
        1 for r in reservations if r["order_id"] in cancelled_orders and r["status"] == "RESERVED"
    )
    unsettled = {"PENDING", "AWAITING_COLLECTION", "REFUND_PENDING"}
    x02 = sum(1 for p in payments if p["order_id"] in cancelled_orders and p["status"] in unsettled)

    counts = {
        "INV-01": inv01,
        "INV-02": inv02,
        "INV-03": inv03,
        "CAT-01": cat01,
        "ORD-01": ord01,
        "ORD-02": ord02,
        "PAY-01": pay01,
        "X-01": x01,
        "X-02": x02,
    }
    return [
        InvariantResult(
            code=check.code,
            scope=check.scope,
            description=check.description,
            violation_count=counts[check.code],
            passed=counts[check.code] == 0,
        )
        for check in CHECKS
    ]


async def run_postgres_checks(
    database_url: str,
    scopes: Iterable[str] | None = None,
) -> list[InvariantResult]:
    """Execute selected read-only invariant queries against a PostgreSQL database."""
    import asyncpg

    allowed = set(scopes) if scopes else None
    selected = [c for c in CHECKS if allowed is None or c.scope in allowed]
    results: list[InvariantResult] = []
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction(readonly=True):
            for check in selected:
                count = int(await conn.fetchval(check.sql))
                results.append(
                    InvariantResult(
                        code=check.code,
                        scope=check.scope,
                        description=check.description,
                        violation_count=count,
                        passed=count == 0,
                    )
                )
    finally:
        await conn.close()
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.environ.get("INVARIANT_DATABASE_URL", ""),
        help="PostgreSQL connection string (or set INVARIANT_DATABASE_URL)",
    )
    parser.add_argument(
        "--scope",
        action="append",
        choices=[
            "commerce_inventory",
            "commerce_catalog",
            "commerce_orders",
            "commerce_payments",
            "cross_schema",
        ],
        help="Limit checks to one or more scopes (default: all)",
    )
    parser.add_argument("--list", action="store_true", help="List invariant definitions without DB")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list:
        for check in CHECKS:
            print(f"{check.code} [{check.scope}]: {check.description}")
        return 0
    if not args.database_url:
        print("Set --database-url or INVARIANT_DATABASE_URL to run live PostgreSQL checks.")
        return 2
    results = asyncio.run(run_postgres_checks(args.database_url, scopes=args.scope))
    if args.as_json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        for item in results:
            status = "PASS" if item.passed else "FAIL"
            print(f"[{status}] {item.code} ({item.scope}): violations={item.violation_count}")
    return 0 if all(item.passed for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
