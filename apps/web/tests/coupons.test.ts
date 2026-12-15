import assert from "node:assert/strict";
import { test } from "node:test";
import { MESSAGES } from "../src/i18n/messages";
import { ApiError } from "../src/lib/api-client";
import { EMPTY_COUPON_FORM, couponFormInput, couponState, describeCoupon, parseCoupon, wholeAmount, type Coupon } from "../src/lib/coupons";
import { couponError, createPayload, normalizeCouponCode, parseQuote } from "../src/lib/orders";

const vi = MESSAGES.vi, en = MESSAGES.en;
const item = { productId: "10000000-0000-4000-8000-000000000011", quantity: 2, sku: "DEMO", name: "Chuột", unitPriceAmount: "200000", lineTotalAmount: "400000", catalogVersion: 3 };
const quote = (extra: Record<string, unknown>) => ({ items: [item], subtotalAmount: "400000", shippingFeeAmount: "30000", totalAmount: "430000", currency: "VND", quotedAt: "2026-12-15T02:00:00Z", ...extra });
const strip = (s: string) => s.replace(/\s/g, " ");

test("a quote's discount comes off the goods, and the total must add up", () => {
  const q = parseQuote(quote({ discountAmount: "40000", couponCode: "SALE10", totalAmount: "390000" }));
  assert.equal(q.discountAmount, "40000");
  assert.equal(q.couponCode, "SALE10");
  // Older answers had no coupon fields: no code, nothing off.
  const old = parseQuote(quote({}));
  assert.equal(old.discountAmount, "0");
  assert.equal(old.couponCode, null);
  for (const bad of [
    { discountAmount: "40000", couponCode: "SALE10" }, // total not reduced
    { discountAmount: "40000", couponCode: null, totalAmount: "390000" }, // a discount with no code
    { discountAmount: "500000", couponCode: "ALL", totalAmount: "30000" }, // more than the goods
    { discountAmount: "-1", couponCode: "X", totalAmount: "430001" },
    { discountAmount: "0", couponCode: 5 },
  ]) assert.throws(() => parseQuote(quote(bad)), ApiError);
});

test("the order repeats the discount the customer saw, and only when a code is applied", () => {
  const recipient = { name: "A", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Đường Thử" };
  const withCode = createPayload(parseQuote(quote({ discountAmount: "40000", couponCode: "SALE10", totalAmount: "390000" })), recipient, "COD", "", "vi");
  assert.equal(withCode.couponCode, "SALE10");
  assert.equal(withCode.expectedDiscountAmount, "40000");
  const plain = createPayload(parseQuote(quote({})), recipient, "COD", "", "vi");
  assert.equal("couponCode" in plain, false);
  assert.equal("expectedDiscountAmount" in plain, false);
});

test("codes are typed loosely and checked like Order checks them", () => {
  assert.equal(normalizeCouponCode("  sale-10 "), "SALE-10");
  for (const bad of ["ab", "-SALE", "GIẢM10", "SALE 10", "X".repeat(33), ""]) assert.equal(normalizeCouponCode(bad), null);
});

test("each refusal of a code has its own sentence in both languages", () => {
  const err = (code: string, details?: unknown) => new ApiError("x", code, 409, "req-1", details);
  assert.equal(couponError(err("COUPON_EXPIRED"), vi, "vi"), vi.checkout.coupon.errors.COUPON_EXPIRED);
  assert.equal(couponError(err("COUPON_LIMIT_REACHED"), en, "en"), "You have already used this code.");
  assert.match(strip(couponError(err("COUPON_MIN_SUBTOTAL", { minSubtotalAmount: "500000" }), vi, "vi") ?? ""), /500\.000/);
  assert.equal(couponError(err("COUPON_MIN_SUBTOTAL", {}), vi, "vi"), vi.checkout.coupon.errors.minSubtotalUnknown);
  assert.equal(couponError(err("PRICE_CHANGED"), vi, "vi"), null);
  assert.equal(couponError(new Error("x"), vi, "vi"), null);
});

test("the admin form is checked before anything is sent", () => {
  const now = new Date("2026-12-15T00:00:00Z");
  const form = (extra: Partial<typeof EMPTY_COUPON_FORM>) => couponFormInput({ ...EMPTY_COUPON_FORM, code: "sale10", value: "10", ...extra }, now);
  assert.deepEqual(form({ maxDiscount: "50.000", minSubtotal: "300,000", usageLimit: "100", description: "  Tết " }), {
    ok: true,
    input: { code: "SALE10", percentOff: 10, maxDiscountAmount: "50000", minSubtotalAmount: "300000", usageLimit: 100, perCustomerLimit: 1, description: "Tết" },
  });
  assert.deepEqual(form({ kind: "amount", value: "20 000", perCustomerLimit: "" }), { ok: true, input: { code: "SALE10", amountOff: "20000", perCustomerLimit: null } });
  const ends = form({ endsAt: "2026-12-31T23:59" });
  assert.ok(ends.ok && ends.input.endsAt && !Number.isNaN(Date.parse(ends.input.endsAt)));
  const problems: [Partial<typeof EMPTY_COUPON_FORM>, string][] = [
    [{ code: "a" }, "code"],
    [{ value: "0" }, "percent"],
    [{ value: "101" }, "percent"],
    [{ value: "7.5" }, "percent"],
    [{ kind: "amount", value: "0" }, "amount"],
    [{ kind: "amount", value: "abc" }, "amount"],
    [{ maxDiscount: "0" }, "maxDiscount"],
    [{ minSubtotal: "-5" }, "minSubtotal"],
    [{ endsAt: "2026-01-01T00:00" }, "endsAt"],
    [{ usageLimit: "0" }, "usageLimit"],
    [{ perCustomerLimit: "1.5" }, "perCustomerLimit"],
  ];
  for (const [extra, problem] of problems) assert.deepEqual(form(extra), { ok: false, problem }, JSON.stringify(extra));
  // Every problem has a sentence in both languages.
  for (const [, problem] of problems) {
    assert.ok(vi.admin.coupons.problems[problem as keyof typeof vi.admin.coupons.problems]);
    assert.ok(en.admin.coupons.problems[problem as keyof typeof en.admin.coupons.problems]);
  }
  assert.equal(wholeAmount("007"), "7");
  assert.equal(wholeAmount("1e5"), null);
});

const coupon: Coupon = {
  id: "c1", code: "SALE10", description: null, percentOff: 10, amountOff: null, maxDiscountAmount: "50000", minSubtotalAmount: "300000",
  startsAt: "2026-12-01T00:00:00Z", endsAt: "2026-12-31T00:00:00Z", usageLimit: 2, perCustomerLimit: 1, isActive: true, usedCount: 0, version: 0, createdAt: "2026-12-01T00:00:00Z",
};

test("the admin list says what a customer typing the code would get", () => {
  const now = new Date("2026-12-15T00:00:00Z");
  assert.equal(couponState(coupon, now), "active");
  assert.equal(couponState({ ...coupon, isActive: false }, now), "off");
  assert.equal(couponState({ ...coupon, startsAt: "2026-12-20T00:00:00Z" }, now), "scheduled");
  assert.equal(couponState({ ...coupon, endsAt: "2026-12-14T00:00:00Z" }, now), "expired");
  assert.equal(couponState({ ...coupon, usedCount: 2 }, now), "usedUp");
  assert.match(strip(describeCoupon(coupon, vi, "vi")), /^Giảm 10%, tối đa 50\.000 ₫ · đơn từ 300\.000 ₫$/);
  assert.match(strip(describeCoupon({ ...coupon, percentOff: null, amountOff: "20000", maxDiscountAmount: null, minSubtotalAmount: "0" }, en, "en")), /20,000.*off$/);
});

test("coupon answers are checked", () => {
  assert.deepEqual(parseCoupon(coupon), coupon);
  for (const bad of [{ percentOff: null }, { amountOff: "1000" }, { usedCount: -1 }, { minSubtotalAmount: 5 }, { endsAt: "soon" }]) {
    assert.throws(() => parseCoupon({ ...coupon, ...bad }), ApiError, JSON.stringify(bad));
  }
});
