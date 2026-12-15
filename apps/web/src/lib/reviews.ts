import { ApiError, apiRequest } from "./api-client";
import { isUuid, object, type OrderRequester } from "./orders";

/**
 * Product reviews, kept by Order (DEC-25). Reading is public; writing needs an order containing
 * the product that was delivered (COMPLETED). Hidden reviews are neither shown nor counted.
 */
export type Review = { id: string; authorName: string | null; rating: number; comment: string | null; createdAt: string; updatedAt: string };
export type RatingSummary = { productId: string; count: number; average: string | null; distribution: number[] };
export type ReviewPage = { summary: RatingSummary; items: Review[]; page: number; pageSize: number; total: number };
export type MyReview = { canReview: boolean; review: Review | null; hidden: boolean };
export type AdminReview = Review & { productId: string; productName: string; customerId: string; isHidden: boolean };
export type AdminReviewPage = { items: AdminReview[]; page: number; pageSize: number; total: number };
export type ReviewInput = { rating: number; comment: string | null };

export const COMMENT_MAX = 1000;
export const SUMMARY_BATCH = 100;

const invalid = (): never => { throw new ApiError("Review data is not valid", "INVALID_RESPONSE", 502); };
const str = (v: unknown): v is string => typeof v === "string";
const count = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0;
const stars = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 1 && (v as number) <= 5;

export function parseReview(v: unknown): Review {
  const row = object(v);
  if (!isUuid(row.id) || !(row.authorName === null || str(row.authorName)) || !stars(row.rating) || !(row.comment === null || str(row.comment)) || !str(row.createdAt) || !str(row.updatedAt)) return invalid();
  return { id: row.id, authorName: row.authorName, rating: row.rating, comment: row.comment, createdAt: row.createdAt, updatedAt: row.updatedAt };
}
export function parseSummary(v: unknown): RatingSummary {
  const row = object(v);
  const d = row.distribution;
  if (!isUuid(row.productId) || !count(row.count) || !(row.average === null || (str(row.average) && /^[1-5]\.[0-9]$/.test(row.average))) || !Array.isArray(d) || d.length !== 5 || !d.every(count)) return invalid();
  const distribution = d as number[];
  if (distribution.reduce((a, b) => a + b, 0) !== row.count || (row.count === 0) !== (row.average === null)) return invalid();
  return { productId: row.productId, count: row.count, average: row.average, distribution };
}
export function parseReviewPage(v: unknown): ReviewPage {
  const row = object(v);
  if (!Array.isArray(row.items) || !Number.isInteger(row.page) || !Number.isInteger(row.pageSize) || !count(row.total)) return invalid();
  return { summary: parseSummary(row.summary), items: row.items.map(parseReview), page: row.page as number, pageSize: row.pageSize as number, total: row.total };
}
export function parseMyReview(v: unknown): MyReview {
  const row = object(v);
  if (typeof row.canReview !== "boolean" || (row.hidden !== undefined && typeof row.hidden !== "boolean")) return invalid();
  return { canReview: row.canReview, review: row.review === null ? null : parseReview(row.review), hidden: row.hidden === true };
}
export function parseAdminReviewPage(v: unknown): AdminReviewPage {
  const row = object(v);
  if (!Array.isArray(row.items) || !Number.isInteger(row.page) || !Number.isInteger(row.pageSize) || !count(row.total)) return invalid();
  const items = row.items.map((raw): AdminReview => {
    const item = object(raw);
    if (!isUuid(item.productId) || !str(item.productName) || !isUuid(item.customerId) || typeof item.isHidden !== "boolean") return invalid();
    return { ...parseReview(item), productId: item.productId, productName: item.productName, customerId: item.customerId, isHidden: item.isHidden };
  });
  return { items, page: row.page as number, pageSize: row.pageSize as number, total: row.total };
}

/** A comment trimmed, and none at all when blank. */
export function reviewInput(rating: number, comment: string): ReviewInput {
  const text = comment.trim();
  return { rating, comment: text ? text : null };
}
export function reviewProblem(input: ReviewInput): "rating" | "comment" | null {
  if (!stars(input.rating)) return "rating";
  if (input.comment !== null && input.comment.length > COMMENT_MAX) return "comment";
  return null;
}
/** Percent of reviews with this many stars, for the bars. */
export function share(summary: RatingSummary, starsGiven: number): number {
  return summary.count ? Math.round((summary.distribution[starsGiven - 1] / summary.count) * 100) : 0;
}

export async function fetchReviews(productId: string, page = 1, pageSize = 10, signal?: AbortSignal): Promise<ReviewPage> {
  if (!isUuid(productId)) throw new Error("Invalid product");
  return parseReviewPage(await apiRequest<unknown>(`/products/${productId}/reviews?page=${page}&pageSize=${pageSize}`, { signal }));
}
/** Summaries for product cards, asked in batches; an id appears once. */
export async function fetchSummaries(productIds: string[], signal?: AbortSignal): Promise<Map<string, RatingSummary>> {
  const ids = [...new Set(productIds.filter(isUuid))];
  const found = new Map<string, RatingSummary>();
  for (let start = 0; start < ids.length; start += SUMMARY_BATCH) {
    const query = ids.slice(start, start + SUMMARY_BATCH).map((id) => `productId=${id}`).join("&");
    const body = object(await apiRequest<unknown>(`/reviews/summary?${query}`, { signal }));
    if (!Array.isArray(body.items)) invalid();
    for (const raw of body.items as unknown[]) { const s = parseSummary(raw); found.set(s.productId, s); }
  }
  return found;
}
const mine = (productId: string) => { if (!isUuid(productId)) throw new Error("Invalid product"); return `/products/${productId}/reviews/mine`; };
export const fetchMyReview = async (send: OrderRequester, productId: string, signal?: AbortSignal) => parseMyReview(await send<unknown>(mine(productId), { signal }));
export const writeReview = async (send: OrderRequester, productId: string, input: ReviewInput) => parseMyReview(await send<unknown>(mine(productId), { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input) }));
export const deleteReview = async (send: OrderRequester, productId: string) => { await send<unknown>(mine(productId), { method: "DELETE" }); };
export async function fetchAdminReviews(send: OrderRequester, query: { page: number; hidden: boolean | null }, signal?: AbortSignal): Promise<AdminReviewPage> {
  const params = new URLSearchParams({ page: String(query.page), pageSize: "20" });
  if (query.hidden !== null) params.set("hidden", String(query.hidden));
  return parseAdminReviewPage(await send<unknown>(`/admin/reviews?${params}`, { signal }));
}
export async function moderateReview(send: OrderRequester, id: string, isHidden: boolean): Promise<AdminReview> {
  if (!isUuid(id)) throw new Error("Invalid review");
  const page = parseAdminReviewPage({ items: [await send<unknown>(`/admin/reviews/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ isHidden }) })], page: 1, pageSize: 1, total: 1 });
  return page.items[0];
}
