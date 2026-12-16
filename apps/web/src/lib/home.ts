import { apiRequest } from "./api-client";
import { fetchProductDetail, type Product } from "./catalog";
import { isUuid } from "./orders";

/** The home page's shelves: best sellers (from Order) and the products this browser viewed. */

export async function fetchBestSellerIds(limit = 8, signal?: AbortSignal): Promise<string[]> {
  const body = await apiRequest<{ productIds?: unknown }>(`/best-sellers?limit=${limit}`, { signal });
  return Array.isArray(body.productIds) ? body.productIds.filter(isUuid).slice(0, limit) : [];
}

/** Products in the order given; one that is gone or no longer sold is left out. */
export async function fetchProductsInOrder(ids: string[], signal?: AbortSignal): Promise<Product[]> {
  const found = await Promise.allSettled(ids.map((id) => fetchProductDetail(id, signal)));
  return found.flatMap((result) => (result.status === "fulfilled" && result.value.status === "ACTIVE" ? [result.value] : []));
}

export const RECENT_KEY = "commerce.recent.v1";
export const RECENT_MAX = 8;

/** Ids of the products viewed last in this browser, newest first. Only ids are kept. */
export function readRecent(storage: Pick<Storage, "getItem"> | null = safeStorage()): string[] {
  try {
    const raw: unknown = JSON.parse(storage?.getItem(RECENT_KEY) ?? "[]");
    return Array.isArray(raw) ? [...new Set(raw.filter(isUuid))].slice(0, RECENT_MAX) : [];
  } catch {
    return [];
  }
}

export function rememberViewed(productId: string, storage: Pick<Storage, "getItem" | "setItem"> | null = safeStorage()): void {
  if (!storage || !isUuid(productId)) return;
  const next = [productId, ...readRecent(storage).filter((id) => id !== productId)].slice(0, RECENT_MAX);
  try { storage.setItem(RECENT_KEY, JSON.stringify(next)); } catch { /* Full or blocked: nothing to remember. */ }
}

function safeStorage(): Storage | null {
  try { return typeof window === "undefined" ? null : window.localStorage; } catch { return null; }
}
