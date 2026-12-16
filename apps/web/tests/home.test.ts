import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { fetchBestSellerIds, fetchProductsInOrder, readRecent, RECENT_KEY, RECENT_MAX, rememberViewed } from "../src/lib/home";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });

function memory(initial?: string) {
  const data = new Map<string, string>(initial === undefined ? [] : [[RECENT_KEY, initial]]);
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => { data.set(k, v); }, data };
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

test("recently viewed keeps unique ids, newest first, at most eight", () => {
  const store = memory();
  for (let n = 1; n <= 10; n += 1) rememberViewed(id(n), store);
  rememberViewed(id(5), store);
  const recent = readRecent(store);
  assert.equal(recent.length, RECENT_MAX);
  assert.deepEqual(recent.slice(0, 3), [id(5), id(10), id(9)]);
  assert.equal(new Set(recent).size, recent.length);
  rememberViewed("not-an-id", store);
  assert.deepEqual(readRecent(store), recent);
});

test("a broken or foreign stored value reads as nothing viewed", () => {
  assert.deepEqual(readRecent(memory("{oops")), []);
  assert.deepEqual(readRecent(memory('{"a":1}')), []);
  assert.deepEqual(readRecent(memory(JSON.stringify([id(1), "x", 3, id(1)]))), [id(1)]);
  assert.deepEqual(readRecent(null), []);
  const full = { getItem: () => null, setItem: () => { throw new Error("QuotaExceededError"); } };
  assert.doesNotThrow(() => rememberViewed(id(1), full));
});

test("best sellers keep only ids, up to the limit", async () => {
  let asked = "";
  globalThis.fetch = (async (input: RequestInfo | URL) => { asked = String(input); return json({ days: 30, productIds: [id(1), "bad", id(2), id(3)] }); }) as typeof fetch;
  assert.deepEqual(await fetchBestSellerIds(2), [id(1), id(2)]);
  assert.equal(asked, "/api/v1/best-sellers?limit=2");
  globalThis.fetch = (async () => json({ days: 30 })) as typeof fetch;
  assert.deepEqual(await fetchBestSellerIds(), []);
});

test("products come back in the given order without missing or hidden ones", async () => {
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const n = Number(String(input).slice(-1));
    if (n === 2) return json({ code: "NOT_FOUND", message: "gone" }, 404);
    return json({ id: id(n), name: `P${n}`, status: n === 4 ? "INACTIVE" : "ACTIVE" });
  }) as typeof fetch;
  const found = await fetchProductsInOrder([id(3), id(2), id(1), id(4)]);
  assert.deepEqual(found.map((p) => p.id), [id(3), id(1)]);
});
