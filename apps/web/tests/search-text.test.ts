import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { fetchSuggestions } from "../src/lib/catalog";
import { foldVietnamese, highlightMatches } from "../src/lib/search-text";

const originalFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = originalFetch;
});

const marked = (text: string, query: string) =>
  highlightMatches(text, query).filter((p) => p.match).map((p) => p.text);

test("foldVietnamese drops case and accents, including đ and decomposed input", () => {
  assert.equal(foldVietnamese("Bàn PHÍM Đen"), "ban phim den");
  assert.equal(foldVietnamese("Bàn phím".normalize("NFD")), "ban phim");
});

test("highlightMatches marks each query word in the original text", () => {
  assert.deepEqual(marked("Bàn phím cơ Keychron", "ban phim"), ["Bàn", "phím"]);
  assert.deepEqual(marked("Đèn màn hình", "den"), ["Đèn"]);
  assert.deepEqual(marked("Chuột không dây", "KHONG"), ["không"]);
  assert.deepEqual(marked("Tai nghe", "xyz"), []);
  assert.deepEqual(marked("Tai nghe", "   "), []);
});

test("highlightMatches keeps all text and merges neighbouring parts", () => {
  const parts = highlightMatches("Bàn phím bàn", "ban");
  assert.equal(parts.map((p) => p.text).join(""), "Bàn phím bàn");
  assert.deepEqual(parts, [
    { text: "Bàn", match: true },
    { text: " phím ", match: false },
    { text: "bàn", match: true },
  ]);
});

test("fetchSuggestions calls the suggest endpoint and returns its items", async () => {
  const item = { id: "p1", slug: "p", name: "Bàn phím", priceAmount: "100", currency: "VND", imageUrl: null };
  globalThis.fetch = async (input) => {
    const url = new URL(String(input), "http://localhost");
    assert.equal(url.pathname, "/api/v1/products/suggest");
    assert.equal(url.searchParams.get("q"), "ban phim");
    return Response.json({ items: [item] });
  };
  assert.deepEqual(await fetchSuggestions("  ban phim "), [item]);
});
