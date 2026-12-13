import assert from "node:assert/strict";
import { test } from "node:test";
import { parsePayment } from "../src/lib/payments";

test("parsePayment accepts payOS checkout payload", () => {
  const payment = parsePayment({
    id: "10000000-0000-4000-8000-000000000201",
    orderId: "10000000-0000-4000-8000-000000000101",
    method: "PAYOS",
    amount: "430000",
    currency: "VND",
    status: "PENDING",
    version: 1,
    refund: null,
    payos: { checkoutUrl: "https://pay.payos.vn/web/x", orderCode: 1000000123, qrCode: null },
  });
  assert.equal(payment.payos?.checkoutUrl, "https://pay.payos.vn/web/x");
});
