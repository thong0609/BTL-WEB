import assert from "node:assert/strict";
import { test } from "node:test";
import type { OrderRequester } from "../src/lib/orders";
import { answerQuestion, askQuestion, fetchAdminQuestions, parseAdminQuestionPage, parseMyQuestions, parseQuestionPage, questionProblem } from "../src/lib/questions";

const Q = { id: "61000000-0000-4000-8000-000000000001", authorName: "T. H. Thông", question: "Có dùng cho Mac?", answer: null, createdAt: "2026-12-16T03:00:00Z", answeredAt: null };
const P = "30000000-0000-4000-8000-000000000001";
const C = "10000000-0000-4000-8000-000000000001";

test("question data is checked", () => {
  assert.equal(parseQuestionPage({ items: [Q], page: 1, pageSize: 5, total: 1 }).items[0].question, "Có dùng cho Mac?");
  assert.equal(parseMyQuestions({ items: [{ ...Q, isHidden: true }], canAsk: false }).items[0].isHidden, true);
  for (const bad of [{ ...Q, id: "x" }, { ...Q, question: 1 }, { ...Q, answer: 3 }, { ...Q, answeredAt: 0 }]) {
    assert.throws(() => parseQuestionPage({ items: [bad], page: 1, pageSize: 5, total: 1 }), { code: "INVALID_RESPONSE" });
  }
  assert.throws(() => parseMyQuestions({ items: [Q], canAsk: true }), { code: "INVALID_RESPONSE" });
  assert.throws(() => parseAdminQuestionPage({ items: [{ ...Q, productId: P, productName: "Chuột", customerId: "x", isHidden: false }], page: 1, pageSize: 20, total: 1 }), { code: "INVALID_RESPONSE" });
});

test("a question must have text, and not too much", () => {
  assert.equal(questionProblem("   "), "empty");
  assert.equal(questionProblem(` ${"x".repeat(500)} `), null);
  assert.equal(questionProblem("x".repeat(501)), "long");
  assert.equal(questionProblem("x".repeat(2000), 2000), null);
});

test("asking and answering send trimmed text to the right place", async () => {
  const calls: { path: string; init?: RequestInit }[] = [];
  const send = (async (path: string, init?: RequestInit) => {
    calls.push({ path, init });
    if (path.startsWith("/admin/questions?")) return { items: [], page: 1, pageSize: 20, total: 0 };
    if (path.startsWith("/admin/")) return { ...Q, answer: "Có", answeredAt: Q.createdAt, productId: P, productName: "Chuột", customerId: C, isHidden: false };
    return { ...Q, isHidden: false };
  }) as OrderRequester;
  await askQuestion(send, P, "  Có dùng cho Mac?  ");
  assert.equal(calls[0].path, `/products/${P}/questions/mine`);
  assert.deepEqual(JSON.parse(String(calls[0].init?.body)), { question: "Có dùng cho Mac?" });
  await answerQuestion(send, Q.id, " Có ");
  assert.equal(calls[1].path, `/admin/questions/${Q.id}/answer`);
  assert.equal(calls[1].init?.method, "PUT");
  await fetchAdminQuestions(send, { page: 2, state: "PENDING" });
  assert.equal(calls[2].path, "/admin/questions?page=2&pageSize=20&state=PENDING");
  await fetchAdminQuestions(send, { page: 1, state: null });
  assert.equal(calls[3].path, "/admin/questions?page=1&pageSize=20");
  await assert.rejects(askQuestion(send, "x", "a"));
});
