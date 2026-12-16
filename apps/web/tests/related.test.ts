import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { fetchBoughtTogether, fetchRelated, withoutRepeats } from "../src/lib/related";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const product = (n: number, status = "ACTIVE") => ({ id: id(n), name: `P${n}`, status });

test("similar products keep only valid products on sale", async () => {
  let asked = "";
  globalThis.fetch = (async (input: RequestInfo | URL) => { asked = String(input); return json({ items: [product(2), product(3, "DRAFT"), { id: "x", status: "ACTIVE" }, null] }); }) as typeof fetch;
  assert.deepEqual((await fetchRelated(id(1))).map((p) => p.id), [id(2)]);
  assert.equal(asked, `/api/v1/products/${id(1)}/related?limit=4`);
});

test("bought together loads each id in order, leaving out itself and what is gone", async () => {
  const asked: string[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = String(input);
    asked.push(url);
    if (url.includes("bought-together")) return json({ days: 180, productIds: [id(3), id(1), "bad", id(4), id(5)] });
    const n = Number(url.slice(-1));
    return n === 4 ? json({ code: "NOT_FOUND", message: "gone" }, 404) : json(product(n));
  }) as typeof fetch;
  assert.deepEqual((await fetchBoughtTogether(id(1))).map((p) => p.id), [id(3), id(5)]);
  assert.ok(asked[0].endsWith(`/products/${id(1)}/bought-together?limit=4`));
  assert.ok(!asked.includes(`/api/v1/products/${id(1)}`));
});

test("a product on both shelves is shown once", () => {
  const a = product(1) as never, b = product(2) as never, c = product(3) as never;
  assert.deepEqual(withoutRepeats([a], [b, a, c]), [b, c]);
});
