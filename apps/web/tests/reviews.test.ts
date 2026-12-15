import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { COMMENT_MAX, fetchAdminReviews, fetchSummaries, moderateReview, parseMyReview, parseReviewPage, parseSummary, reviewInput, reviewProblem, share, writeReview } from "../src/lib/reviews";
import type { OrderRequester } from "../src/lib/orders";

const P = "00000000-0000-4000-8000-000000000001";
const R = "00000000-0000-4000-8000-0000000000aa";
const C = "00000000-0000-4000-8000-0000000000cc";
const review = { id: R, authorName: "T. H. Thông", rating: 4, comment: "Tốt", createdAt: "2026-12-01T00:00:00Z", updatedAt: "2026-12-01T00:00:00Z" };
const summary = { productId: P, count: 3, average: "4.3", distribution: [0, 0, 0, 2, 1] };
const originalFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = originalFetch; });

test("summaries must add up and carry an average only when counted", () => {
  assert.deepEqual(parseSummary(summary), summary);
  assert.deepEqual(parseSummary({ productId: P, count: 0, average: null, distribution: [0, 0, 0, 0, 0] }).average, null);
  for (const patch of [{ count: 4 }, { average: null }, { average: "4.33" }, { average: 4.3 }, { distribution: [0, 0, 2, 1] }, { productId: "x" }]) assert.throws(() => parseSummary({ ...summary, ...patch }), { code: "INVALID_RESPONSE" });
  assert.throws(() => parseSummary({ productId: P, count: 0, average: "5.0", distribution: [0, 0, 0, 0, 0] }), { code: "INVALID_RESPONSE" });
});

test("review pages and my review are validated", () => {
  const page = parseReviewPage({ summary, items: [review], page: 1, pageSize: 10, total: 1 });
  assert.equal(page.items[0].authorName, "T. H. Thông");
  for (const bad of [{ rating: 0 }, { rating: 6 }, { rating: 4.5 }, { comment: 1 }, { id: "nope" }]) assert.throws(() => parseReviewPage({ summary, items: [{ ...review, ...bad }], page: 1, pageSize: 10, total: 1 }), { code: "INVALID_RESPONSE" });
  assert.deepEqual(parseMyReview({ canReview: false, review: null }), { canReview: false, review: null, hidden: false });
  assert.equal(parseMyReview({ canReview: true, review, hidden: true }).hidden, true);
  assert.throws(() => parseMyReview({ canReview: "yes", review: null }), { code: "INVALID_RESPONSE" });
});

test("input is trimmed, blank comments become none, limits are checked", () => {
  assert.deepEqual(reviewInput(5, "  hay  "), { rating: 5, comment: "hay" });
  assert.deepEqual(reviewInput(5, "   "), { rating: 5, comment: null });
  assert.equal(reviewProblem({ rating: 0, comment: null }), "rating");
  assert.equal(reviewProblem({ rating: 3, comment: "x".repeat(COMMENT_MAX + 1) }), "comment");
  assert.equal(reviewProblem({ rating: 3, comment: "x".repeat(COMMENT_MAX) }), null);
  assert.equal(share(summary, 4), 67);
  assert.equal(share({ ...summary, count: 0, average: null, distribution: [0, 0, 0, 0, 0] }, 5), 0);
});

test("summaries are asked once per id, in batches of 100", async () => {
  const urls: string[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = String(input);
    urls.push(url);
    const ids = new URL(url, "http://x").searchParams.getAll("productId");
    return new Response(JSON.stringify({ items: ids.map((productId) => ({ productId, count: 0, average: null, distribution: [0, 0, 0, 0, 0] })) }), { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  const ids = Array.from({ length: 150 }, (_, i) => `00000000-0000-4000-8000-${String(i).padStart(12, "0")}`);
  const found = await fetchSummaries([...ids, ids[0], "not-a-uuid"]);
  assert.equal(urls.length, 2);
  assert.equal(found.size, 150);
  assert.equal(new URL(urls[0], "http://x").searchParams.getAll("productId").length, 100);
});

test("writing, admin listing and moderation send the right requests", async () => {
  const calls: { path: string; init?: RequestInit }[] = [];
  const send = (async (path: string, init?: RequestInit) => {
    calls.push({ path, init });
    if (path.endsWith("/mine")) return { canReview: true, review, hidden: false };
    if (path.startsWith("/admin/reviews?")) return { items: [{ ...review, productId: P, productName: "Chuột", customerId: C, isHidden: false }], page: 1, pageSize: 20, total: 1 };
    return { ...review, productId: P, productName: "Chuột", customerId: C, isHidden: true };
  }) as OrderRequester;
  await writeReview(send, P, { rating: 4, comment: "Tốt" });
  assert.equal(calls[0].path, `/products/${P}/reviews/mine`);
  assert.equal(calls[0].init?.method, "PUT");
  assert.deepEqual(JSON.parse(String(calls[0].init?.body)), { rating: 4, comment: "Tốt" });
  await fetchAdminReviews(send, { page: 2, hidden: true });
  assert.equal(calls[1].path, "/admin/reviews?page=2&pageSize=20&hidden=true");
  await fetchAdminReviews(send, { page: 1, hidden: null });
  assert.equal(calls[2].path, "/admin/reviews?page=1&pageSize=20");
  assert.equal((await moderateReview(send, R, true)).isHidden, true);
  assert.deepEqual(JSON.parse(String(calls[3].init?.body)), { isHidden: true });
  await assert.rejects(() => writeReview(send, "../x", { rating: 1, comment: null }));
  await assert.rejects(() => moderateReview(send, "x", true));
});
