import { apiRequest } from "./api-client";
import type { Product } from "./catalog";
import { fetchProductsInOrder } from "./home";
import { isUuid } from "./orders";

/** The product page's shelves: similar products (Catalog) and what is bought with it (Order). */

export const RELATED_PER_SHELF = 4;

export async function fetchRelated(productId: string, signal?: AbortSignal): Promise<Product[]> {
  const body = await apiRequest<{ items?: unknown }>(`/products/${productId}/related?limit=${RELATED_PER_SHELF}`, { signal });
  return Array.isArray(body.items) ? (body.items as Product[]).filter((p) => isUuid(p?.id) && p.status === "ACTIVE") : [];
}

export async function fetchBoughtTogether(productId: string, signal?: AbortSignal): Promise<Product[]> {
  const body = await apiRequest<{ productIds?: unknown }>(`/products/${productId}/bought-together?limit=${RELATED_PER_SHELF}`, { signal });
  const ids = Array.isArray(body.productIds) ? body.productIds.filter(isUuid).filter((id) => id !== productId) : [];
  return fetchProductsInOrder(ids.slice(0, RELATED_PER_SHELF), signal);
}

/** A product on both shelves is shown once, with what is bought together. */
export function withoutRepeats(together: Product[], related: Product[]): Product[] {
  const seen = new Set(together.map((p) => p.id));
  return related.filter((p) => !seen.has(p.id));
}
