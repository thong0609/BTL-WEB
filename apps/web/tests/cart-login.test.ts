import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { createSessionManager } from "../src/lib/auth/session";
import {
  addToCart,
  cartKey,
  clearOrderSession,
  maxCartLines,
  maxLineQuantity,
  mutate,
  readCart,
  readPending,
} from "../src/lib/order-intent";

const PRODUCT_A = "70000000-0000-4000-8000-000000000101";
const PRODUCT_B = "70000000-0000-4000-8000-000000000102";
const USER_ID = "10000000-0000-4000-8000-000000000044";
const originalFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = originalFetch;
});

class MemoryStorage implements Storage {
  data = new Map<string, string>();
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(index: number) {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    this.data.set(key, value);
  }
}

test("AT-04: anonymous browser cart stays intact across login without calling inventory", async () => {
  const storage = new MemoryStorage();
  const seenPaths: string[] = [];

  addToCart(storage, PRODUCT_A, 2);
  addToCart(storage, PRODUCT_B, 1);
  addToCart(storage, PRODUCT_B, 3);
  assert.deepEqual(readCart(storage), [
    { productId: PRODUCT_A, quantity: 2 },
    { productId: PRODUCT_B, quantity: 4 },
  ]);

  globalThis.fetch = async (input) => {
    const path = String(input);
    seenPaths.push(path);
    if (path === "/api/v1/auth/login") {
      return Response.json({
        accessToken: "at04-unit-token",
        expiresIn: 900,
        user: {
          id: USER_ID,
          email: "at04@example.test",
          fullName: "Khách AT04",
          role: "CUSTOMER",
          status: "ACTIVE",
          emailVerified: true,
        },
      });
    }
    return new Response(null, { status: 404 });
  };

  const session = createSessionManager({ lock: (task) => task() });
  await session.login("at04@example.test", "secret-password");

  assert.deepEqual(seenPaths, ["/api/v1/auth/login"]);
  assert.deepEqual(readCart(storage), [
    { productId: PRODUCT_A, quantity: 2 },
    { productId: PRODUCT_B, quantity: 4 },
  ]);
});

test("AT-04: clearing order session on logout removes pending intents but keeps cart items", async () => {
  const storage = new MemoryStorage();
  addToCart(storage, PRODUCT_A, 1);

  await assert.rejects(
    mutate(storage, USER_ID, "/orders", { items: [{ productId: PRODUCT_A, quantity: 1 }] }, async () => {
      throw new ApiError("timeout", "REQUEST_TIMEOUT", 0);
    }),
  );
  assert.ok(readPending(storage, USER_ID, "/orders"));

  clearOrderSession(storage);

  assert.equal(readPending(storage, USER_ID, "/orders"), null);
  assert.deepEqual(readCart(storage), [{ productId: PRODUCT_A, quantity: 1 }]);
});

test("AT-04: cart enforces line and quantity caps and recovers from tampered storage", () => {
  const storage = new MemoryStorage();
  const capped = addToCart(storage, PRODUCT_A, maxLineQuantity);
  assert.equal(capped.capped, false);
  const overflow = addToCart(storage, PRODUCT_A, 5);
  assert.equal(overflow.capped, true);
  assert.equal(overflow.quantity, maxLineQuantity);

  storage.clear();
  for (let i = 0; i < maxCartLines; i++) {
    const suffix = i.toString(16).padStart(12, "0");
    addToCart(storage, `70000000-0000-4000-8000-${suffix}`, 1);
  }
  assert.throws(() => addToCart(storage, PRODUCT_B, 1), /CART_FULL/);

  storage.setItem(cartKey, "{broken-json");
  assert.deepEqual(readCart(storage), []);
});
