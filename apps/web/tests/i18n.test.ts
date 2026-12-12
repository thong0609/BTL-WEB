import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { DEFAULT_LOCALE, pickLocale } from "../src/i18n/config";
import { formatMoney } from "../src/i18n/format";
import { MESSAGES } from "../src/i18n/messages";
import { clientErrorText } from "../src/i18n/errors";
import { ApiError } from "../src/lib/api-client";
import { userError } from "../src/lib/orders";

test("the cookie wins, then Accept-Language by weight, then Vietnamese", () => {
  assert.equal(pickLocale("en", "vi-VN,vi;q=0.9"), "en");
  assert.equal(pickLocale("vi", "en-US"), "vi");
  assert.equal(pickLocale(undefined, "en-GB,en;q=0.9,vi;q=0.8"), "en");
  assert.equal(pickLocale(undefined, "fr-FR,vi;q=0.5,en;q=0.7"), "en");
  assert.equal(pickLocale(undefined, "vi;q=0.9,en;q=0"), "vi");
  assert.equal(pickLocale("de", "fr,ja"), DEFAULT_LOCALE);
  assert.equal(pickLocale(undefined, undefined), "vi");
  assert.equal(pickLocale(undefined, "  ,;q=,en;q=abc"), "vi");
});

test("money stays in VND, written the way each language writes numbers", () => {
  assert.equal(formatMoney("1234567", "vi").replace(/\s/g, " "), "1.234.567 ₫");
  assert.equal(formatMoney(1234567, "en"), "₫1,234,567");
  assert.equal(formatMoney("not-a-number", "vi").replace(/\s/g, " "), "0 ₫");
});

test("errors are worded in the page's language and never repeat the server's text", () => {
  const offline = new ApiError("Network error", "NETWORK_ERROR", 0);
  assert.equal(clientErrorText(offline, MESSAGES.en), MESSAGES.en.errors.network);
  assert.equal(clientErrorText(offline, MESSAGES.vi), MESSAGES.vi.errors.network);
  assert.equal(clientErrorText(new ApiError("Product not found", "NOT_FOUND", 404), MESSAGES.en), null);
  const conflict = new ApiError("Order state conflict", "ORDER_STATE_CONFLICT", 409, "req-9");
  assert.equal(userError(conflict, MESSAGES.en), `${MESSAGES.en.orders.errors.ORDER_STATE_CONFLICT} Reference: req-9`);
  assert.doesNotMatch(userError(new ApiError("internal detail", "BOOM", 500), MESSAGES.en), /internal detail/);
});

type Tree = { [key: string]: unknown };

function shape(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "object" && value !== null) return shape(value as Tree, path);
    // A function must take the same number of values in both languages.
    return [`${path}:${typeof value}${typeof value === "function" ? (value as () => string).length : ""}`];
  });
}

test("both dictionaries have the same keys, kinds and parameters", () => {
  assert.deepEqual(shape(MESSAGES.en as unknown as Tree), shape(MESSAGES.vi as unknown as Tree));
});

test("no text is left empty, and English is not Vietnamese copied over", () => {
  const strings = (tree: Tree): string[] =>
    Object.values(tree).flatMap((value) =>
      typeof value === "string" ? [value] : typeof value === "object" && value !== null ? strings(value as Tree) : [],
    );
  const vi = strings(MESSAGES.vi as unknown as Tree);
  const en = strings(MESSAGES.en as unknown as Tree);
  assert.ok(vi.every((s) => s.trim()) && en.every((s) => s.trim()));
  // Language names are the same on purpose (each is written in its own language), and so is "Email".
  const same = en.filter((s, i) => s === vi[i] && !["Tiếng Việt", "English", "Email"].includes(s));
  assert.deepEqual(same, []);
});

// Vietnamese letters with a diacritic that English never uses.
const VIETNAMESE = /[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/;
const SRC = fileURLToPath(new URL("../src", import.meta.url));
// Not translated yet; each PR of the i18n work removes its pages from this list.
const PENDING = new Set([
  "app/admin/categories/page.tsx",
  "app/admin/inventory/page.tsx",
  "app/admin/orders/[id]/page.tsx",
  "app/admin/orders/page.tsx",
  "app/admin/page.tsx",
  "app/admin/products/[id]/edit/page.tsx",
  "app/admin/products/[id]/page.tsx",
  "app/admin/products/new/page.tsx",
  "app/admin/products/page.tsx",
  "components/connection-check.tsx",
  "components/inventory/dashboard.tsx",
  "components/inventory/history.tsx",
  "components/inventory/stock-form.tsx",
  "components/inventory/ui.tsx",
  "lib/health.ts",
  "lib/inventory-preview.ts",
  "lib/inventory.ts",
]);

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(ts|tsx)$/.test(name) ? [path] : [];
  });
}

/** Code without comments and without lines marked i18n-ignore (accent folding, slugs). */
function visibleText(source: string): string {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .split("\n")
    .filter((line) => !line.includes("i18n-ignore"))
    .map((line) => line.replace(/(^|[^:"'`])\/\/.*$/, "$1"))
    .join("\n");
}

test("text shown to people comes from the dictionaries", () => {
  const files = sourceFiles(SRC)
    .map((path) => relative(SRC, path).split("\\").join("/"))
    .filter((path) => !path.startsWith("i18n/messages/"));
  const withVietnamese = files.filter((path) => VIETNAMESE.test(visibleText(readFileSync(join(SRC, path), "utf8"))));
  assert.deepEqual(withVietnamese.filter((path) => !PENDING.has(path)), [], "move this text into src/i18n/messages");
  // A translated page must leave the list, so the list only shrinks.
  assert.deepEqual([...PENDING].filter((path) => !withVietnamese.includes(path)), [], "remove from PENDING");
});
