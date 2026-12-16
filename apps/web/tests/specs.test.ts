import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { fetchProducts } from "../src/lib/catalog";
import { fetchFacets, parseSpecParam, readSpecs, SPEC_FILTERS_MAX, specParam, toggleSpec, withSpecs } from "../src/lib/specs";

const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

test("a spec choice splits at the first colon and is trimmed", () => {
  assert.deepEqual(parseSpecParam(" Kết nối : Bluetooth "), { key: "Kết nối", value: "Bluetooth" });
  assert.deepEqual(parseSpecParam("Tỷ lệ:16:9"), { key: "Tỷ lệ", value: "16:9" });
  for (const bad of ["Hãng", ":Alpha", "Hãng:  ", `${"k".repeat(101)}:v`]) assert.equal(parseSpecParam(bad), null, bad);
  assert.equal(specParam({ key: "DPI", value: "1600" }), "DPI:1600");
});

test("choices from the address are unique, valid and limited", () => {
  const params = new URLSearchParams();
  for (const raw of ["Hãng:Alpha", "bad", "Hãng:Alpha", "Hãng:Beta", ...Array.from({ length: 12 }, (_, i) => `DPI:${i}`)]) params.append("spec", raw);
  const chosen = readSpecs(params);
  assert.equal(chosen.length, SPEC_FILTERS_MAX);
  assert.deepEqual(chosen.slice(0, 2), [{ key: "Hãng", value: "Alpha" }, { key: "Hãng", value: "Beta" }]);
});

test("toggling adds or removes one choice and the query keeps the rest", () => {
  const one = toggleSpec([], "Hãng", "Alpha");
  const two = toggleSpec(one, "Kết nối", "USB");
  assert.deepEqual(toggleSpec(two, "Hãng", "Alpha"), [{ key: "Kết nối", value: "USB" }]);
  const full = Array.from({ length: SPEC_FILTERS_MAX }, (_, i) => ({ key: "DPI", value: String(i) }));
  assert.equal(toggleSpec(full, "Hãng", "Alpha"), full);
  const next = withSpecs(new URLSearchParams("q=chuot&spec=Old:1&page=2"), two);
  assert.equal(next.toString(), "q=chuot&page=2&spec=H%C3%A3ng%3AAlpha&spec=K%E1%BA%BFt+n%E1%BB%91i%3AUSB");
});

test("the list asks for every spec, and facets drop what is malformed", async () => {
  const urls: string[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    urls.push(String(input));
    return String(input).includes("facets")
      ? json({ items: [{ key: "Hãng", values: [{ value: "Alpha", count: 2 }] }, { key: "x", values: [{ value: 1, count: 1 }] }, null] })
      : json({ items: [], page: 1, pageSize: 16, total: 0 });
  }) as typeof fetch;
  await fetchProducts({ categoryId: "c", specs: ["Hãng:Alpha", "DPI:1600"] });
  const listed = new URL(urls[0], "http://x");
  assert.deepEqual(listed.searchParams.getAll("spec"), ["Hãng:Alpha", "DPI:1600"]);
  assert.equal(listed.searchParams.get("categoryId"), "c");
  assert.deepEqual(await fetchFacets({ categoryId: "c", q: "" }), [{ key: "Hãng", values: [{ value: "Alpha", count: 2 }] }]);
  assert.equal(urls[1], "/api/v1/products/facets?categoryId=c");
});
