import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { createSessionManager } from "../src/lib/auth/session";
import { addToCart, cartKey, clearOrderSession, mutate, readCart, readPending } from "../src/lib/order-intent";
import { actionPath, createPayload, formatMoney, freeShippingGap, normalizeRecipient, recipientErrors, serverRecipientErrors, orderPost, orderWriteTimeoutMs, parseAccepted, parseCart, parseOrder, parseQuote, parseStatusCounts, shouldPoll, userError } from "../src/lib/orders";
import { MESSAGES } from "../src/i18n/messages";

const fixture = JSON.parse(readFileSync(new URL("../../../docs/order/fixtures/http.json", import.meta.url), "utf-8"));
const quote = fixture.examples.find((e: { name: string }) => e.name === "quote").responseBody;
const create = fixture.examples.find((e: { name: string }) => e.name === "create_cod").requestBody;
const accepted = fixture.examples.find((e: { name: string }) => e.name === "create_cod").responseBody;
const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });
class MemoryStorage implements Storage {
  data = new Map<string, string>();
  get length() { return this.data.size; }
  clear() { this.data.clear(); }
  getItem(k: string) { return this.data.get(k) ?? null; }
  key(i: number) { return [...this.data.keys()][i] ?? null; }
  removeItem(k: string) { this.data.delete(k); }
  setItem(k: string, v: string) { this.data.set(k, v); }
}
test("quote totals remain exact above JS safe integer; malformed totals/versions are rejected", () => {
  const q = parseQuote(quote);
  assert.equal(q.totalAmount, "430000");
  const big = structuredClone(quote);
  big.items[0].unitPriceAmount = "9007199254740993";
  big.items[0].lineTotalAmount = big.subtotalAmount = "18014398509481986";
  big.totalAmount = "18014398509511986";
  assert.equal(parseQuote(big).totalAmount, "18014398509511986");
  assert.equal(formatMoney("9007199254740993", "vi").replace(/\s/g, " "), "9.007.199.254.740.993 ₫");
  assert.equal(formatMoney("9007199254740993", "en"), "₫9,007,199,254,740,993");
  for (const patch of [{ totalAmount: 430000 }, { totalAmount: "430001" }, { items: [{ ...quote.items[0], catalogVersion: true }] }, { items: [quote.items[0], quote.items[0]] }]) assert.throws(() => parseQuote({ ...quote, ...patch }), { code: "INVALID_RESPONSE" });
});
test("create uses confirmed prices, version and shipping; does not send user/status/total", () => {
  assert.deepEqual(createPayload(parseQuote(quote), create.recipient, "COD", create.note, "vi"), { ...create, locale: "vi" });
  assert.equal(createPayload(parseQuote(quote), create.recipient, "COD", create.note, "en").locale, "en");
});
test("cart rejects duplicated/invalid IDs, boolean quantity and over 50 lines", () => {
  assert.deepEqual(parseCart([{ productId: create.items[0].productId, quantity: 2 }]), [{ productId: create.items[0].productId, quantity: 2 }]);
  for (const value of [[{ productId: "not-uuid", quantity: 2 }], [{ ...create.items[0], quantity: true }], [create.items[0], create.items[0]], new Array(51).fill(create.items[0])]) assert.throws(() => parseCart(value));
});
test("detail uses saved names/prices, validates actions, and polls only active workflows", () => {
  const raw = { ...quote, id: accepted.orderId, orderNumber: accepted.orderNumber, customerId: "10000000-0000-4000-8000-000000000001", status: "PROCESSING", paymentStatus: null, paymentId: null, paymentMethod: "COD", recipient: { name: create.recipient.name, phone: create.recipient.phone, address: "Số 12 đường giả lập, khu thử nghiệm, Phường Bến Thành, Thành phố Hồ Chí Minh", provinceCode: "79", wardCode: "26743" }, note: create.note, createdAt: quote.quotedAt, workflow: { phase: "CHECKOUT", state: "WAITING", requiresAttention: false }, history: [], allowedActions: [] };
  const detail = parseOrder(raw);
  assert.equal(detail.items[0].name, quote.items[0].name);
  assert.equal(shouldPoll(detail), true);
  assert.equal(shouldPoll({ ...detail, status: "CANCELLED" }), false);
  assert.equal(shouldPoll({ ...detail, workflow: { ...detail.workflow, phase: "IDLE" } }), false);
  assert.throws(() => parseOrder({ ...raw, allowedActions: ["DELETE"] }));
});
test("customer action path cannot invoke admin actions; POST carries bearer and key", async () => {
  assert.throws(() => actionPath(accepted.orderId, "DISPATCH", false));
  assert.equal(actionPath(accepted.orderId, "RECORD_EXCEPTION", true), `/admin/orders/${accepted.orderId}/exceptions`);
  globalThis.fetch = async (path, init) => {
    const headers = new Headers(init?.headers);
    if (path === "/api/v1/auth/login") {
      assert.equal(headers.get("Authorization"), null);
      return Response.json({ accessToken: "only-test", expiresIn: 900, user: { id: accepted.orderId, email: "a@example.test", fullName: "A", role: "CUSTOMER", status: "ACTIVE" } });
    }
    assert.equal(path, "/api/v1/orders");
    assert.equal(headers.get("Authorization"), "Bearer only-test");
    assert.equal(headers.get("Idempotency-Key"), "same-request");
    assert.deepEqual(JSON.parse(String(init?.body)), create);
    return Response.json(accepted, { status: 202 });
  };
  // Order pages send through the one shared session, which adds the Bearer token itself.
  const session = createSessionManager({ lock: (task) => task() });
  await session.login("a@example.test", "secret-password");
  assert.deepEqual(await orderPost("/orders", session.authorizedRequest, create, parseAccepted, "same-request"), accepted);
});
test("without a session an order request is refused before anything is sent", async () => {
  globalThis.fetch = async () => assert.fail("must not send");
  const session = createSessionManager({ lock: (task) => task() });
  await assert.rejects(orderPost("/orders", session.authorizedRequest, create, parseAccepted, "k"), (error: unknown) => error instanceof ApiError && error.status === 401);
});
test("timeout/reload retries exact key and body; editing an unresolved request is blocked", async () => {
  const storage = new MemoryStorage();
  let first = "";
  await assert.rejects(mutate(storage, "a", "/orders", create, async (intent) => { first = intent.key; throw new ApiError("timeout", "REQUEST_TIMEOUT", 0); }));
  assert.deepEqual(readPending(storage, "a", "/orders")?.body, create);
  assert.equal(readPending(storage, "b", "/orders"), null);
  await assert.rejects(mutate(storage, "a", "/orders", { ...create, note: "changed" }, async () => assert.fail("must not send")), /PENDING_REQUEST_CHANGED/);
  assert.deepEqual(await mutate(storage, "a", "/orders", structuredClone(create), async (intent) => { assert.equal(intent.key, first); return accepted; }), accepted);
  assert.equal(readPending(storage, "a", "/orders"), null);
});
test("price change clears old intent and explicit new confirmation receives a new key", async () => {
  const storage = new MemoryStorage();
  let first = "";
  await assert.rejects(mutate(storage, "a", "/orders", create, async (intent) => { first = intent.key; throw new ApiError("changed", "PRICE_CHANGED", 409, "test", { quote }); }));
  await mutate(storage, "a", "/orders", { ...create, expectedShippingFeeAmount: "40000" }, async (intent) => { assert.notEqual(intent.key, first); return accepted; });
});
test("5xx and malformed success retain intent; no HTTP if storage cannot persist", async () => {
  for (const error of [new ApiError("busy", "DEPENDENCY_UNAVAILABLE", 503), new ApiError("bad response", "INVALID_RESPONSE", 502)]) {
    const storage = new MemoryStorage();
    await assert.rejects(mutate(storage, "a", "/orders", create, async () => { throw error; }));
    assert.ok(readPending(storage, "a", "/orders"));
  }
  const storage = new MemoryStorage();
  storage.setItem = () => { throw new Error("quota exceeded"); };
  await assert.rejects(mutate(storage, "a", "/orders", create, async () => assert.fail("must not send")), /quota/);
});
test("logout removes pending address data without deleting unrelated browser state", async () => {
  const storage = new MemoryStorage(); storage.setItem("unrelated", "keep");
  await assert.rejects(mutate(storage, "a", "/orders", create, async () => { throw new Error("network"); }));
  clearOrderSession(storage);
  assert.equal(storage.length, 1); assert.equal(storage.getItem("unrelated"), "keep");
});
test("addToCart appends, merges and caps lines; unreadable carts start empty", () => {
  const storage = new MemoryStorage();
  const a = "11111111-1111-4111-8111-111111111111", b = "22222222-2222-4222-8222-222222222222";
  assert.deepEqual(addToCart(storage, a, 2), { items: [{ productId: a, quantity: 2 }], quantity: 2, capped: false });
  assert.deepEqual(addToCart(storage, b, 1).items, [{ productId: a, quantity: 2 }, { productId: b, quantity: 1 }]);
  assert.deepEqual(addToCart(storage, a, 3).items[0], { productId: a, quantity: 5 });
  const capped = addToCart(storage, a, 999);
  assert.equal(capped.quantity, 999);
  assert.equal(capped.capped, true);
  assert.deepEqual(readCart(storage), capped.items);
  for (const quantity of [0, 1.5, 1000]) assert.throws(() => addToCart(storage, a, quantity), /INVALID_QUANTITY/);
  assert.throws(() => addToCart(storage, "not-a-uuid", 1));
  storage.setItem(cartKey, "{broken");
  assert.deepEqual(readCart(storage), []);
  assert.deepEqual(addToCart(storage, a, 1).items, [{ productId: a, quantity: 1 }]);
});
test("addToCart refuses a 51st distinct product but still tops up an existing line", () => {
  const storage = new MemoryStorage();
  const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
  storage.setItem(cartKey, JSON.stringify(Array.from({ length: 50 }, (_, n) => ({ productId: id(n), quantity: 1 }))));
  assert.throws(() => addToCart(storage, id(50), 1), /CART_FULL/);
  assert.equal(addToCart(storage, id(0), 1).quantity, 2);
});
test("order writes wait longer than the default; a gateway timeout keeps the intent for a same-key retry", async () => {
  const seen: { timeoutMs?: number }[] = [];
  const send = (async (_path: string, init?: { timeoutMs?: number }) => { seen.push(init ?? {}); return accepted; }) as Parameters<typeof orderPost>[1];
  await orderPost("/orders", send, create, parseAccepted, "k");
  assert.equal(seen[0].timeoutMs, orderWriteTimeoutMs);
  assert.ok(orderWriteTimeoutMs > 25_000 && orderWriteTimeoutMs < 30_000);
  const storage = new MemoryStorage();
  const timeout = new ApiError("Order did not answer in time", "UPSTREAM_TIMEOUT", 504);
  await assert.rejects(mutate(storage, "u1", "/orders", create, async () => { throw timeout; }));
  assert.ok(readPending(storage, "u1", "/orders"));
  assert.match(userError(timeout, MESSAGES.vi), /có thể vẫn đang được xử lý/);
  assert.match(userError(timeout, MESSAGES.en), /may still be in progress/);
});

test("recipient is checked before sending, with the same limits as Order", () => {
  const ok = normalizeRecipient({ name: " Tô Huy Thông ", phone: "+84 374-680.461", provinceCode: "01", wardCode: " 00166", streetAddress: " Số 1 Đại Cồ Việt " });
  assert.deepEqual(ok, { name: "Tô Huy Thông", phone: "+84374680461", provinceCode: "01", wardCode: "00166", streetAddress: "Số 1 Đại Cồ Việt" });
  assert.deepEqual(recipientErrors(ok), {});
  const place = { provinceCode: "79", wardCode: "26743" };
  assert.deepEqual(Object.keys(recipientErrors(normalizeRecipient({ name: "A", phone: "0374680461", ...place, streetAddress: " 1 " }))), ["streetAddress"]);
  assert.deepEqual(Object.keys(recipientErrors({ name: "", phone: "12ab", ...place, streetAddress: "x".repeat(301) })), ["name", "phone", "streetAddress"]);
  assert.equal(recipientErrors({ name: "A", phone: "1234567", ...place, streetAddress: "12 Lê Lợi" }).phone !== undefined, true);
  // No province: only the province is marked; a ward is asked for once there is one.
  assert.deepEqual(Object.keys(recipientErrors({ name: "A", phone: "0374680461", provinceCode: "", wardCode: "", streetAddress: "12 Lê Lợi" })), ["provinceCode"]);
  assert.deepEqual(Object.keys(recipientErrors({ name: "A", phone: "0374680461", provinceCode: "79", wardCode: "", streetAddress: "12 Lê Lợi" })), ["wardCode"]);
  // A ward of another province, by the unit list.
  const onlyBenThanh = (p: string, w: string) => p === "79" && w === "26743";
  assert.deepEqual(Object.keys(recipientErrors({ name: "A", phone: "0374680461", provinceCode: "01", wardCode: "26743", streetAddress: "12 Lê Lợi" }, onlyBenThanh)), ["wardCode"]);
});

test("server validation errors are mapped back to the recipient fields", () => {
  const error = new ApiError("bad", "VALIDATION_ERROR", 400, "req", { fields: [{ field: "body.recipient.streetAddress", type: "string_too_short" }, { field: "body.note", type: "x" }] });
  assert.deepEqual(Object.keys(serverRecipientErrors(error)), ["streetAddress"]);
  // Order checks the province/ward pair on the whole recipient.
  const pair = new ApiError("bad", "VALIDATION_ERROR", 400, "req", { fields: [{ field: "body.recipient", type: "value_error" }] });
  assert.deepEqual(Object.keys(serverRecipientErrors(pair)), ["wardCode"]);
  assert.deepEqual(serverRecipientErrors(new ApiError("bad", "PRICE_CHANGED", 409)), {});
  assert.deepEqual(serverRecipientErrors(new ApiError("bad", "VALIDATION_ERROR", 400, "req", "not-an-object")), {});
});

test("order counts must cover every status and add up to the total", () => {
  const byStatus = { PROCESSING: 1, AWAITING_CONFIRMATION: 2, PREPARING: 0, SHIPPING: 1, COMPLETED: 3, CANCELLING: 0, CANCELLED: 1, REJECTED: 0 };
  const counts = parseStatusCounts({ byStatus: { ...byStatus, EXTRA: 9 }, requiresAttention: 1, total: 8 });
  assert.deepEqual(counts, { byStatus, requiresAttention: 1, total: 8 });
  const missing: Partial<typeof byStatus> = { ...byStatus };
  delete missing.SHIPPING;
  for (const bad of [
    { byStatus: missing, requiresAttention: 0, total: 7 },
    { byStatus, requiresAttention: 0, total: 9 },
    { byStatus: { ...byStatus, PREPARING: -1 }, requiresAttention: 0, total: 7 },
    { byStatus, requiresAttention: "1", total: 8 },
    { byStatus: [], requiresAttention: 0, total: 0 },
  ]) assert.throws(() => parseStatusCounts(bad), (e: unknown) => e instanceof ApiError && e.code === "INVALID_RESPONSE");
});

test("a quote says how the fee was set, and how much more ships free", () => {
  const base = { items: [{ productId: "10000000-0000-4000-8000-000000000011", quantity: 2, sku: "M", name: "Chuột", unitPriceAmount: "200000", lineTotalAmount: "400000", catalogVersion: 1 }], subtotalAmount: "400000", shippingFeeAmount: "40000", discountAmount: "0", couponCode: null, totalAmount: "440000", currency: "VND", quotedAt: "2026-12-15T02:00:00Z" };
  assert.equal(parseQuote({ ...base, shippingZone: "OTHER_REGION", freeShippingMinSubtotalAmount: "1000000" }).shippingZone, "OTHER_REGION");
  assert.equal(parseQuote({ ...base, shippingZone: null, freeShippingMinSubtotalAmount: null }).shippingZone, null);
  // Older Order versions send neither field.
  assert.equal(parseQuote(base).shippingZone, undefined);
  assert.throws(() => parseQuote({ ...base, shippingZone: "MOON" }));
  assert.throws(() => parseQuote({ ...base, freeShippingMinSubtotalAmount: "-1" }));
  assert.equal(freeShippingGap({ subtotalAmount: "400000", freeShippingMinSubtotalAmount: "1000000" }), "600000");
  assert.equal(freeShippingGap({ subtotalAmount: "1000000", freeShippingMinSubtotalAmount: "1000000" }), null);
  assert.equal(freeShippingGap({ subtotalAmount: "1", freeShippingMinSubtotalAmount: null }), null);
});
