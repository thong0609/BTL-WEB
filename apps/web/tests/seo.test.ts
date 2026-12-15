import assert from "node:assert/strict";
import { test } from "node:test";
import type { Product } from "../src/lib/catalog";
import { jsonLdText, metaDescription, productJsonLd, productParam, productPath, siteOrigin } from "../src/lib/seo";

const product: Product = {
  id: "70000000-0000-4000-8000-000000000001", sku: "KB-1", slug: "ban-phim", name: "Bàn phím", categoryId: "10000000-0000-4000-8000-000000000001",
  description: "  Bàn phím cơ  ", specifications: {}, priceAmount: "1890000", currency: "VND", status: "ACTIVE", version: 1, availability: "OUT_OF_STOCK",
  images: [{ id: "a", url: "/api/v1/catalog/images/x.png", altText: null, sortOrder: 0 }],
};

test("an address names a slug, an older id link, or nothing", () => {
  assert.deepEqual(productParam("ban-phim-co"), { kind: "slug", value: "ban-phim-co" });
  assert.deepEqual(productParam("70000000-0000-4000-8000-00000000000A"), { kind: "id", value: "70000000-0000-4000-8000-00000000000a" });
  for (const bad of ["Ban-phim", "ban_phim", "a--b", "-a", "%E0%A4%A", "a".repeat(181), ""]) assert.equal(productParam(bad), null, bad);
  assert.equal(productPath(product), "/products/ban-phim");
});

test("the site origin must be a plain http(s) origin", () => {
  assert.equal(siteOrigin("https://shop.example.test/"), "https://shop.example.test");
  for (const bad of [undefined, "", "ftp://x", "https://u:p@x", "https://x/shop", "https://x/?a=1", "not a url"]) assert.equal(siteOrigin(bad), "http://localhost:3100");
});

test("descriptions are one line, cut at a word, with a fallback", () => {
  assert.equal(metaDescription("  a\n\n b  ", "x"), "a b");
  assert.equal(metaDescription("   ", "fallback"), "fallback");
  const long = metaDescription("chuột ".repeat(60), "x");
  assert.ok(long.length <= 160 && long.endsWith("chuột…"), long);
});

test("Product data carries the offer, stock, images and the rating only when reviewed", () => {
  type Data = { url: string; description: string; image: string[]; offers: Record<string, unknown>; aggregateRating?: unknown };
  const data = productJsonLd(product, "https://shop.example.test") as Data;
  assert.equal(data.url, "https://shop.example.test/products/ban-phim");
  assert.equal(data.description, "Bàn phím cơ");
  assert.deepEqual(data.image, ["https://shop.example.test/api/v1/catalog/images/x.png"]);
  assert.equal(data.offers.availability, "https://schema.org/OutOfStock");
  assert.equal(data.offers.price, "1890000");
  assert.equal(data.aggregateRating, undefined);
  assert.equal((productJsonLd({ ...product, availability: "UNKNOWN" }, "https://x") as Data).offers.availability, undefined);
  assert.equal(productJsonLd(product, "https://x", { productId: product.id, count: 0, average: null, distribution: [0, 0, 0, 0, 0] }).aggregateRating, undefined);
  assert.deepEqual(productJsonLd(product, "https://x", { productId: product.id, count: 2, average: "4.5", distribution: [0, 0, 0, 1, 1] }).aggregateRating, { "@type": "AggregateRating", ratingValue: "4.5", reviewCount: 2, bestRating: 5, worstRating: 1 });
});

test("JSON for the page cannot close its script tag", () => {
  const text = jsonLdText({ name: "</script><script>alert(1)</script> & \u2028" });
  assert.ok(!text.includes("<") && !text.includes(">") && !text.includes("&"));
  assert.deepEqual(JSON.parse(text), { name: "</script><script>alert(1)</script> & \u2028" });
});
