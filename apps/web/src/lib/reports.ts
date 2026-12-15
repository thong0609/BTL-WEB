import { ApiError } from "./api-client";
import { isUuid, object, type OrderRequester } from "./orders";

/** Revenue report (admin): COMPLETED orders by Vietnam day or month, and the best sellers. */
export type Group = "DAY" | "MONTH";
export type RevenueTotals = { orderCount: number; revenueAmount: string; subtotalAmount: string; discountAmount: string; shippingFeeAmount: string; itemsSold: number; averageOrderAmount: string };
export type RevenuePoint = { period: string; orderCount: number; revenueAmount: string };
export type TopProduct = { productId: string; productName: string; productSku: string; quantity: number; revenueAmount: string };
export type RevenueReport = { from: string; to: string; groupBy: Group; totals: RevenueTotals; series: RevenuePoint[]; topProducts: TopProduct[] };
export type Range = { from: string; to: string; groupBy: Group };

const invalid = (): never => { throw new ApiError("Report data is not valid", "INVALID_RESPONSE", 502); };
const count = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) >= 0;
const money = (v: unknown): v is string => typeof v === "string" && /^[0-9]{1,19}$/.test(v);
const DAY = /^\d{4}-\d{2}-\d{2}$/;

export function parseRevenueReport(v: unknown): RevenueReport {
  const row = object(v);
  const t = object(row.totals);
  if (typeof row.from !== "string" || !DAY.test(row.from) || typeof row.to !== "string" || !DAY.test(row.to) || (row.groupBy !== "DAY" && row.groupBy !== "MONTH")) return invalid();
  if (!count(t.orderCount) || !count(t.itemsSold) || ![t.revenueAmount, t.subtotalAmount, t.discountAmount, t.shippingFeeAmount, t.averageOrderAmount].every(money)) return invalid();
  if (!Array.isArray(row.series) || !Array.isArray(row.topProducts) || row.topProducts.length > 10) return invalid();
  const period = row.groupBy === "DAY" ? DAY : /^\d{4}-\d{2}$/;
  const series = row.series.map((raw): RevenuePoint => {
    const p = object(raw);
    if (typeof p.period !== "string" || !period.test(p.period) || !count(p.orderCount) || !money(p.revenueAmount)) return invalid();
    return { period: p.period, orderCount: p.orderCount, revenueAmount: p.revenueAmount };
  });
  const topProducts = row.topProducts.map((raw): TopProduct => {
    const p = object(raw);
    if (!isUuid(p.productId) || typeof p.productName !== "string" || typeof p.productSku !== "string" || !count(p.quantity) || !money(p.revenueAmount)) return invalid();
    return { productId: p.productId, productName: p.productName, productSku: p.productSku, quantity: p.quantity, revenueAmount: p.revenueAmount };
  });
  return {
    from: row.from, to: row.to, groupBy: row.groupBy,
    totals: { orderCount: t.orderCount, itemsSold: t.itemsSold, revenueAmount: t.revenueAmount as string, subtotalAmount: t.subtotalAmount as string, discountAmount: t.discountAmount as string, shippingFeeAmount: t.shippingFeeAmount as string, averageOrderAmount: t.averageOrderAmount as string },
    series, topProducts,
  };
}

export async function fetchRevenue(send: OrderRequester, range: Range, signal?: AbortSignal): Promise<RevenueReport> {
  const params = new URLSearchParams({ from: range.from, to: range.to, groupBy: range.groupBy });
  return parseRevenueReport(await send<unknown>(`/admin/reports/revenue?${params}`, { signal }));
}

/** Today in Vietnam (UTC+7, no daylight saving), as YYYY-MM-DD. */
export function vietnamToday(now = new Date()): string {
  return new Date(now.getTime() + 7 * 3600_000).toISOString().slice(0, 10);
}
const shift = (day: string, days: number) => new Date(Date.parse(`${day}T00:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10);

export type Preset = "7d" | "30d" | "thisMonth" | "12m";
export const PRESETS: Preset[] = ["7d", "30d", "thisMonth", "12m"];
/** The quick ranges, ending today (Vietnam): the last 7 or 30 days, this month, the last 12 months. */
export function presetRange(preset: Preset, today: string): Range {
  if (preset === "7d") return { from: shift(today, -6), to: today, groupBy: "DAY" };
  if (preset === "30d") return { from: shift(today, -29), to: today, groupBy: "DAY" };
  if (preset === "thisMonth") return { from: `${today.slice(0, 8)}01`, to: today, groupBy: "DAY" };
  const [y, m] = today.split("-").map(Number);
  const start = new Date(Date.UTC(y, m - 1 - 11, 1)).toISOString().slice(0, 10);
  return { from: start, to: today, groupBy: "MONTH" };
}

/** Why a custom range cannot be asked for, mirroring Order's limits; null when it can. */
export function rangeProblem(range: Range): "order" | "tooLong" | "invalid" | null {
  if (!DAY.test(range.from) || !DAY.test(range.to) || Number.isNaN(Date.parse(range.from)) || Number.isNaN(Date.parse(range.to))) return "invalid";
  if (range.from < "2000-01-01" || range.to > "2100-12-31") return "invalid";
  if (range.to < range.from) return "order";
  const days = (Date.parse(range.to) - Date.parse(range.from)) / 86_400_000 + 1;
  const months = (Number(range.to.slice(0, 4)) - Number(range.from.slice(0, 4))) * 12 + Number(range.to.slice(5, 7)) - Number(range.from.slice(5, 7)) + 1;
  if (range.groupBy === "DAY" ? days > 366 : months > 36) return "tooLong";
  return null;
}

/** Round axis steps from 0 to at least `max`: 1, 2, 2.5 or 5 times a power of ten, about four of them. */
export function axisTicks(max: number, target = 4): number[] {
  if (!(max > 0)) return [0];
  const raw = max / target;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * power).find((s) => s >= raw) ?? 10 * power;
  const top = Math.ceil(max / step) * step;
  return Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
}
