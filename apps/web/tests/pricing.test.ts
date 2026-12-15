import assert from "node:assert/strict";
import { test } from "node:test";
import { discountPercent, pricePreview } from "../src/lib/catalog";

test("the percent saved is rounded down and needs a higher valid earlier price", () => {
  assert.equal(discountPercent("250000", "300000"), 16); // 16.67% shown as 16, never 17
  assert.equal(discountPercent("150000", "300000"), 50);
  assert.equal(discountPercent("299000", "300000"), null); // 0.33%: no badge
  assert.equal(discountPercent("300000", "300000"), null);
  assert.equal(discountPercent("310000", "300000"), null);
  assert.equal(discountPercent("250000", null), null);
  assert.equal(discountPercent("250000", undefined), null);
  assert.equal(discountPercent("abc", "300000"), null);
  assert.equal(discountPercent("250000", "-300000"), null);
  // Exact on amounts past Number's safe range.
  assert.equal(discountPercent("9007199254740993", "9007199254740995"), null);
  assert.equal(discountPercent("4593671619917908", "9007199254740995"), 48); // 48.99...%
});

test("the admin preview follows the Catalog rule", () => {
  assert.deepEqual(pricePreview("250000", "300000", "300000"), { kind: "sale", was: "300000", percent: 16 });
  assert.deepEqual(pricePreview(" 300000 ", "300000", "300000"), { kind: "unchanged" });
  assert.deepEqual(pricePreview("0300000", "300000", "300000"), { kind: "unchanged" });
  // Not below the lowest of the last 30 days: no reduction, and the page says why.
  assert.deepEqual(pricePreview("260000", "400000", "250000"), { kind: "none", lowest: "250000" });
  assert.deepEqual(pricePreview("350000", "300000", "300000"), { kind: "none", lowest: "300000" });
  // Below, but by under 1%: nothing is shown either.
  assert.deepEqual(pricePreview("299900", "300000", "300000"), { kind: "none", lowest: "300000" });
  assert.deepEqual(pricePreview("250000", "300000", null), { kind: "noHistory" });
  assert.equal(pricePreview("", "300000", "300000"), null);
  assert.equal(pricePreview("12.5", "300000", "300000"), null);
});
