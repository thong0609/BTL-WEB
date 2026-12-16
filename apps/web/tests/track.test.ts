import assert from "node:assert/strict";
import { test } from "node:test";
import { parseTrackedOrder, trackProblem } from "../src/lib/track";

const ORDER = {
  orderNumber: "3F2A0000000040008000000000000001", status: "SHIPPING", paymentMethod: "COD", paymentStatus: null, recipientName: "K. T. A",
  items: [{ name: "Chuột", quantity: 2, lineTotalAmount: "500000" }], subtotalAmount: "500000", shippingFeeAmount: "30000", discountAmount: "0",
  totalAmount: "530000", currency: "VND", createdAt: "2026-12-16T03:00:00Z", history: [{ toStatus: "PROCESSING", createdAt: "2026-12-16T03:00:00Z" }],
};

test("a tracked order is checked", () => {
  assert.equal(parseTrackedOrder(ORDER).items[0].quantity, 2);
  for (const bad of [{ ...ORDER, status: "LOST" }, { ...ORDER, totalAmount: "-1" }, { ...ORDER, items: [{ name: "x", quantity: 1.5, lineTotalAmount: "1" }] },
    { ...ORDER, history: [{ toStatus: "PROCESSING" }] }, { ...ORDER, currency: "USD" }, { ...ORDER, recipientName: 3 }]) {
    assert.throws(() => parseTrackedOrder(bad), { code: "INVALID_RESPONSE" });
  }
});

test("the form is checked before anything is sent", () => {
  assert.equal(trackProblem("#3f2a-0000 0000", "0900 000 001"), null);
  assert.equal(trackProblem("", "0900000001"), "number");
  assert.equal(trackProblem("ĐƠN-123", "0900000001"), "number");
  assert.equal(trackProblem("3F2A00000000", "12345"), "phone");
  assert.equal(trackProblem("3F2A00000000", "+84 900 000 001"), null);
});
