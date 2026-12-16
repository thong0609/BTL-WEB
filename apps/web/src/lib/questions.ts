import { ApiError, apiRequest } from "./api-client";
import { isUuid, object, type OrderRequester } from "./orders";

/**
 * Questions under a product, kept by Order (DEC-31). Anyone reads the answered ones; a signed-in
 * customer asks and sees their own, answered or not; the shop answers and may hide.
 */
export type Question = { id: string; authorName: string | null; question: string; answer: string | null; createdAt: string; answeredAt: string | null };
export type QuestionPage = { items: Question[]; page: number; pageSize: number; total: number };
export type MyQuestion = Question & { isHidden: boolean };
export type MyQuestions = { items: MyQuestion[]; canAsk: boolean };
export type AdminQuestion = Question & { productId: string; productName: string; customerId: string; isHidden: boolean };
export type AdminQuestionPage = { items: AdminQuestion[]; page: number; pageSize: number; total: number };
export type QuestionState = "PENDING" | "ANSWERED" | "HIDDEN";

export const QUESTION_MAX = 500;
export const ANSWER_MAX = 2000;

const invalid = (): never => { throw new ApiError("Question data is not valid", "INVALID_RESPONSE", 502); };
const str = (v: unknown): v is string => typeof v === "string";
const count = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0;
const nullable = (v: unknown): v is string | null => v === null || str(v);

export function parseQuestion(v: unknown): Question {
  const row = object(v);
  if (!isUuid(row.id) || !nullable(row.authorName) || !str(row.question) || !nullable(row.answer) || !str(row.createdAt) || !nullable(row.answeredAt)) return invalid();
  return { id: row.id, authorName: row.authorName, question: row.question, answer: row.answer, createdAt: row.createdAt, answeredAt: row.answeredAt };
}
function parsePage<T>(v: unknown, item: (raw: unknown) => T): { items: T[]; page: number; pageSize: number; total: number } {
  const row = object(v);
  if (!Array.isArray(row.items) || !Number.isInteger(row.page) || !Number.isInteger(row.pageSize) || !count(row.total)) return invalid();
  return { items: row.items.map(item), page: row.page as number, pageSize: row.pageSize as number, total: row.total };
}
export const parseQuestionPage = (v: unknown): QuestionPage => parsePage(v, parseQuestion);
export function parseMyQuestion(v: unknown): MyQuestion {
  const row = object(v);
  if (typeof row.isHidden !== "boolean") return invalid();
  return { ...parseQuestion(row), isHidden: row.isHidden };
}
export function parseMyQuestions(v: unknown): MyQuestions {
  const row = object(v);
  if (!Array.isArray(row.items) || typeof row.canAsk !== "boolean") return invalid();
  return { items: row.items.map(parseMyQuestion), canAsk: row.canAsk };
}
export function parseAdminQuestion(v: unknown): AdminQuestion {
  const row = object(v);
  if (!isUuid(row.productId) || !str(row.productName) || !isUuid(row.customerId) || typeof row.isHidden !== "boolean") return invalid();
  return { ...parseQuestion(row), productId: row.productId, productName: row.productName, customerId: row.customerId, isHidden: row.isHidden };
}
export const parseAdminQuestionPage = (v: unknown): AdminQuestionPage => parsePage(v, parseAdminQuestion);

/** "empty" or "long" when the text cannot be sent; trimmed text otherwise. */
export function questionProblem(text: string, max = QUESTION_MAX): "empty" | "long" | null {
  const trimmed = text.trim();
  if (!trimmed) return "empty";
  return trimmed.length > max ? "long" : null;
}

const product = (productId: string) => { if (!isUuid(productId)) throw new Error("Invalid product"); return `/products/${productId}/questions`; };
const json = (method: string, body: unknown) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export async function fetchQuestions(productId: string, page = 1, pageSize = 5, signal?: AbortSignal): Promise<QuestionPage> {
  return parseQuestionPage(await apiRequest<unknown>(`${product(productId)}?page=${page}&pageSize=${pageSize}`, { signal }));
}
export const fetchMyQuestions = async (send: OrderRequester, productId: string, signal?: AbortSignal) => parseMyQuestions(await send<unknown>(`${product(productId)}/mine`, { signal }));
export const askQuestion = async (send: OrderRequester, productId: string, question: string) => parseMyQuestion(await send<unknown>(`${product(productId)}/mine`, json("POST", { question: question.trim() })));

export async function fetchAdminQuestions(send: OrderRequester, query: { page: number; state: QuestionState | null }, signal?: AbortSignal): Promise<AdminQuestionPage> {
  const params = new URLSearchParams({ page: String(query.page), pageSize: "20" });
  if (query.state) params.set("state", query.state);
  return parseAdminQuestionPage(await send<unknown>(`/admin/questions?${params}`, { signal }));
}
const admin = (id: string) => { if (!isUuid(id)) throw new Error("Invalid question"); return `/admin/questions/${id}`; };
export const answerQuestion = async (send: OrderRequester, id: string, answer: string) => parseAdminQuestion(await send<unknown>(`${admin(id)}/answer`, json("PUT", { answer: answer.trim() })));
export const moderateQuestion = async (send: OrderRequester, id: string, isHidden: boolean) => parseAdminQuestion(await send<unknown>(admin(id), json("PATCH", { isHidden })));
