import type { Locale } from "@/i18n/config";
import { formatMoney } from "@/i18n/format";
import type { Messages } from "@/i18n/messages";
import { ApiError } from "./api-client";
import { normalizeCouponCode, type OrderRequester } from "./orders";

/** A discount code as Order's admin API returns it (money as strings of whole VND). */
export type Coupon = {
  id: string;
  code: string;
  description: string | null;
  percentOff: number | null;
  amountOff: string | null;
  maxDiscountAmount: string | null;
  minSubtotalAmount: string;
  startsAt: string;
  endsAt: string | null;
  usageLimit: number | null;
  perCustomerLimit: number | null;
  isActive: boolean;
  /** Orders using the code that were not cancelled or rejected. */
  usedCount: number;
  version: number;
  createdAt: string;
};
export type CouponInput = {
  code: string;
  description?: string;
  percentOff?: number;
  amountOff?: string;
  maxDiscountAmount?: string;
  minSubtotalAmount?: string;
  startsAt?: string;
  endsAt?: string;
  usageLimit?: number;
  perCustomerLimit?: number | null;
  isActive?: boolean;
};
export type CouponPatch = Partial<Omit<CouponInput, "code" | "description" | "maxDiscountAmount" | "endsAt" | "usageLimit">> & {
  description?: string | null;
  maxDiscountAmount?: string | null;
  endsAt?: string | null;
  usageLimit?: number | null;
  expectedVersion: number;
};

const LIMIT_MAX = 1_000_000;
const moneyText = (v: unknown): v is string => typeof v === "string" && /^[0-9]{1,19}$/.test(v);
const count = (v: unknown, min: number): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= min;
const when = (v: unknown): v is string => typeof v === "string" && !Number.isNaN(Date.parse(v));

function invalid(): never { throw new ApiError("Coupon data is not valid", "INVALID_RESPONSE", 502); }

export function parseCoupon(v: unknown): Coupon {
  if (!v || typeof v !== "object") return invalid();
  const c = v as Record<string, unknown>;
  const ok = typeof c.id === "string" && typeof c.code === "string"
    && (c.description === null || typeof c.description === "string")
    && (c.percentOff === null || (count(c.percentOff, 1) && c.percentOff <= 100))
    && (c.amountOff === null || moneyText(c.amountOff))
    && (c.percentOff === null) !== (c.amountOff === null)
    && (c.maxDiscountAmount === null || moneyText(c.maxDiscountAmount))
    && moneyText(c.minSubtotalAmount) && when(c.startsAt) && (c.endsAt === null || when(c.endsAt))
    && (c.usageLimit === null || count(c.usageLimit, 1)) && (c.perCustomerLimit === null || count(c.perCustomerLimit, 1))
    && typeof c.isActive === "boolean" && count(c.usedCount, 0) && count(c.version, 0) && when(c.createdAt);
  return ok ? (c as Coupon) : invalid();
}

export function parseCouponList(v: unknown): Coupon[] {
  const items = (v as { items?: unknown } | null)?.items;
  return Array.isArray(items) ? items.map(parseCoupon) : invalid();
}

// `send` is the signed-in admin's authorizedRequest (SessionGate's session.request).
export async function fetchAdminCoupons(send: OrderRequester, signal?: AbortSignal): Promise<Coupon[]> {
  return parseCouponList(await send<unknown>("/admin/coupons", { signal }));
}

export async function createAdminCoupon(input: CouponInput, send: OrderRequester): Promise<Coupon> {
  return parseCoupon(await send<unknown>("/admin/coupons", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input) }));
}

export async function patchAdminCoupon(id: string, patch: CouponPatch, send: OrderRequester): Promise<Coupon> {
  return parseCoupon(await send<unknown>(`/admin/coupons/${encodeURIComponent(id)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) }));
}

/** The admin form's fields, as typed. Money in whole VND; endsAt from <input type="datetime-local">. */
export type CouponForm = {
  code: string;
  kind: "percent" | "amount";
  value: string;
  maxDiscount: string;
  minSubtotal: string;
  endsAt: string;
  usageLimit: string;
  perCustomerLimit: string;
  description: string;
};
export const EMPTY_COUPON_FORM: CouponForm = { code: "", kind: "percent", value: "", maxDiscount: "", minSubtotal: "", endsAt: "", usageLimit: "", perCustomerLimit: "1", description: "" };
export type CouponFormProblem = keyof Messages["admin"]["coupons"]["problems"];

/** Digits typed with or without thousands separators ("50.000", "50,000", "50 000"). */
export function wholeAmount(text: string): string | null {
  const digits = text.trim().replace(/[.,\s]/g, "");
  if (!/^[0-9]{1,15}$/.test(digits)) return null;
  return digits.replace(/^0+(?=.)/, "");
}

function limit(text: string): number | null | undefined {
  if (!text.trim()) return null;
  const n = Number(text.trim());
  return Number.isInteger(n) && n >= 1 && n <= LIMIT_MAX ? n : undefined;
}

/** Checks the form like Order does, so most mistakes are named before anything is sent. */
export function couponFormInput(form: CouponForm, now: Date = new Date()): { ok: true; input: CouponInput } | { ok: false; problem: CouponFormProblem } {
  const code = normalizeCouponCode(form.code);
  if (!code) return { ok: false, problem: "code" };
  const input: CouponInput = { code };
  if (form.kind === "percent") {
    const pct = Number(form.value.trim());
    if (!Number.isInteger(pct) || pct < 1 || pct > 100) return { ok: false, problem: "percent" };
    input.percentOff = pct;
    if (form.maxDiscount.trim()) {
      const cap = wholeAmount(form.maxDiscount);
      if (!cap || cap === "0") return { ok: false, problem: "maxDiscount" };
      input.maxDiscountAmount = cap;
    }
  } else {
    const amount = wholeAmount(form.value);
    if (!amount || amount === "0") return { ok: false, problem: "amount" };
    input.amountOff = amount;
  }
  if (form.minSubtotal.trim()) {
    const min = wholeAmount(form.minSubtotal);
    if (min === null) return { ok: false, problem: "minSubtotal" };
    input.minSubtotalAmount = min;
  }
  if (form.endsAt.trim()) {
    const ends = new Date(form.endsAt);
    if (Number.isNaN(ends.getTime()) || ends <= now) return { ok: false, problem: "endsAt" };
    input.endsAt = ends.toISOString();
  }
  const total = limit(form.usageLimit);
  if (total === undefined) return { ok: false, problem: "usageLimit" };
  if (total !== null) input.usageLimit = total;
  const each = limit(form.perCustomerLimit);
  if (each === undefined) return { ok: false, problem: "perCustomerLimit" };
  input.perCustomerLimit = each;
  if (form.description.trim()) input.description = form.description.trim().slice(0, 500);
  return { ok: true, input };
}

export type CouponState = "active" | "off" | "scheduled" | "expired" | "usedUp";

/** What a customer typing the code now would get, as far as the coupon alone decides. */
export function couponState(coupon: Coupon, now: Date = new Date()): CouponState {
  if (!coupon.isActive) return "off";
  if (Date.parse(coupon.startsAt) > now.getTime()) return "scheduled";
  if (coupon.endsAt && Date.parse(coupon.endsAt) <= now.getTime()) return "expired";
  if (coupon.usageLimit !== null && coupon.usedCount >= coupon.usageLimit) return "usedUp";
  return "active";
}

/** "10% off, up to 50,000 ₫ · orders from 300,000 ₫", in the page's language. */
export function describeCoupon(coupon: Coupon, m: Messages, locale: Locale): string {
  const t = m.admin.coupons;
  const off = coupon.percentOff !== null
    ? t.percentOff(coupon.percentOff, coupon.maxDiscountAmount ? formatMoney(coupon.maxDiscountAmount, locale) : null)
    : t.amountOff(formatMoney(coupon.amountOff ?? "0", locale));
  return coupon.minSubtotalAmount !== "0" ? `${off} · ${t.minSubtotal(formatMoney(coupon.minSubtotalAmount, locale))}` : off;
}
