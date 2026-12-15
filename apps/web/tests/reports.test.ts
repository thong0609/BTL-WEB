import assert from "node:assert/strict";
import { test } from "node:test";
import type { OrderRequester } from "../src/lib/orders";
import { axisTicks, fetchRevenue, parseRevenueReport, presetRange, rangeProblem, vietnamToday } from "../src/lib/reports";

const P = "00000000-0000-4000-8000-000000000001";
const report = {
  from: "2026-12-01", to: "2026-12-02", groupBy: "DAY", timeZone: "Asia/Ho_Chi_Minh",
  totals: { orderCount: 3, revenueAmount: "1290000", subtotalAmount: "1200000", discountAmount: "0", shippingFeeAmount: "90000", itemsSold: 6, averageOrderAmount: "430000" },
  series: [{ period: "2026-12-01", orderCount: 2, revenueAmount: "860000" }, { period: "2026-12-02", orderCount: 1, revenueAmount: "430000" }],
  topProducts: [{ productId: P, productName: "Chuột", productSku: "MS-1", quantity: 6, revenueAmount: "1200000" }],
};

test("reports are validated, money stays a string", () => {
  const parsed = parseRevenueReport(report);
  assert.equal(parsed.totals.revenueAmount, "1290000");
  assert.equal(parsed.series.length, 2);
  for (const patch of [{ groupBy: "WEEK" }, { from: "1/12/2026" }, { totals: { ...report.totals, revenueAmount: 1290000 } }, { series: [{ period: "2026-12", orderCount: 1, revenueAmount: "1" }] }, { topProducts: Array(11).fill(report.topProducts[0]) }, { topProducts: [{ ...report.topProducts[0], productId: "x" }] }]) {
    assert.throws(() => parseRevenueReport({ ...report, ...patch }), { code: "INVALID_RESPONSE" }, JSON.stringify(patch));
  }
  assert.equal(parseRevenueReport({ ...report, groupBy: "MONTH", series: [{ period: "2026-12", orderCount: 3, revenueAmount: "1290000" }] }).series[0].period, "2026-12");
});

test("today is the Vietnam date, and quick ranges end on it", () => {
  assert.equal(vietnamToday(new Date("2026-12-14T16:59:00Z")), "2026-12-14");
  assert.equal(vietnamToday(new Date("2026-12-14T17:00:00Z")), "2026-12-15");
  assert.deepEqual(presetRange("7d", "2026-12-15"), { from: "2026-12-09", to: "2026-12-15", groupBy: "DAY" });
  assert.deepEqual(presetRange("30d", "2026-03-01"), { from: "2026-01-31", to: "2026-03-01", groupBy: "DAY" });
  assert.deepEqual(presetRange("thisMonth", "2026-12-15"), { from: "2026-12-01", to: "2026-12-15", groupBy: "DAY" });
  assert.deepEqual(presetRange("12m", "2026-12-15"), { from: "2026-01-01", to: "2026-12-15", groupBy: "MONTH" });
  assert.deepEqual(presetRange("12m", "2026-03-31"), { from: "2025-04-01", to: "2026-03-31", groupBy: "MONTH" });
});

test("custom ranges follow Order's limits", () => {
  assert.equal(rangeProblem({ from: "2026-01-01", to: "2026-12-31", groupBy: "DAY" }), null);
  assert.equal(rangeProblem({ from: "2028-01-01", to: "2028-12-31", groupBy: "DAY" }), null); // 366 days
  assert.equal(rangeProblem({ from: "2026-01-01", to: "2027-01-02", groupBy: "DAY" }), "tooLong");
  assert.equal(rangeProblem({ from: "2024-01-01", to: "2026-12-31", groupBy: "MONTH" }), null);
  assert.equal(rangeProblem({ from: "2024-01-01", to: "2027-01-01", groupBy: "MONTH" }), "tooLong");
  assert.equal(rangeProblem({ from: "2026-12-02", to: "2026-12-01", groupBy: "DAY" }), "order");
  assert.equal(rangeProblem({ from: "", to: "2026-12-01", groupBy: "DAY" }), "invalid");
  assert.equal(rangeProblem({ from: "1999-12-31", to: "2000-01-01", groupBy: "DAY" }), "invalid");
});

test("axis steps are round and reach the largest value", () => {
  assert.deepEqual(axisTicks(0), [0]);
  assert.deepEqual(axisTicks(860000), [0, 250000, 500000, 750000, 1000000]);
  assert.deepEqual(axisTicks(4), [0, 1, 2, 3, 4]);
  assert.deepEqual(axisTicks(9_000_000), [0, 2_500_000, 5_000_000, 7_500_000, 10_000_000]);
});

test("the report is asked for with the chosen range", async () => {
  const paths: string[] = [];
  const send = (async (path: string) => { paths.push(path); return report; }) as OrderRequester;
  await fetchRevenue(send, { from: "2026-12-01", to: "2026-12-02", groupBy: "DAY" });
  assert.equal(paths[0], "/admin/reports/revenue?from=2026-12-01&to=2026-12-02&groupBy=DAY");
});
