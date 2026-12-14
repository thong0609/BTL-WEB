import assert from "node:assert/strict";
import { test } from "node:test";
import { awaitingTransfer, paymentMethodOf, type Order } from "../src/lib/orders";
import { parsePayment } from "../src/lib/payments";

const payment = {
  id: "10000000-0000-4000-8000-000000000201",
  orderId: "10000000-0000-4000-8000-000000000101",
  method: "PAYOS",
  amount: "430000",
  currency: "VND",
  status: "PENDING",
  version: 1,
  refund: null,
  payos: {
    checkoutUrl: "https://pay.payos.vn/web/x",
    orderCode: 1000000123,
    qrCode: "000201010212",
    expiresAt: "2026-12-14T10:15:00Z",
  },
};

test("parsePayment keeps the payOS transfer details", () => {
  const parsed = parsePayment(payment);
  assert.deepEqual(parsed.payos, payment.payos);
  assert.equal(parsePayment({ ...payment, method: "COD", payos: null }).payos, null);
});

test("parsePayment refuses a payOS page that is not https", () => {
  for (const checkoutUrl of ["http://pay.payos.vn/web/x", "javascript:alert(1)", "not a url"]) {
    assert.throws(() => parsePayment({ ...payment, payos: { ...payment.payos, checkoutUrl } }), { code: "INVALID_RESPONSE" });
  }
});

test("parsePayment refuses unknown statuses and broken expiry times", () => {
  assert.throws(() => parsePayment({ ...payment, status: "PAID" }), { code: "INVALID_RESPONSE" });
  assert.throws(() => parsePayment({ ...payment, payos: { ...payment.payos, expiresAt: "soon" } }), { code: "INVALID_RESPONSE" });
});

test("only a processing payOS order with a pending payment waits for a transfer", () => {
  const order = { paymentMethod: "PAYOS", status: "PROCESSING", paymentStatus: "PENDING" } as Order;
  assert.equal(awaitingTransfer(order), true);
  assert.equal(awaitingTransfer({ ...order, paymentStatus: "SUCCEEDED" }), false);
  assert.equal(awaitingTransfer({ ...order, paymentMethod: "COD" }), false);
});

test("paymentMethodOf falls back to COD for anything unknown", () => {
  assert.equal(paymentMethodOf("PAYOS"), "PAYOS");
  assert.equal(paymentMethodOf("BITCOIN"), "COD");
  assert.equal(paymentMethodOf(null), "COD");
});
