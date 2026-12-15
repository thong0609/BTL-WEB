import { cache } from "react";
import type { Product } from "./catalog";
import { parseSummary, type RatingSummary } from "./reviews";
import { productParam } from "./seo";

/**
 * Reads made while the server renders a page (SEO), straight to the gateway. When the gateway
 * does not answer, the page still renders and the browser loads the product as before.
 */
export type Loaded = { kind: "found"; product: Product } | { kind: "missing" } | { kind: "unavailable" };

const TIMEOUT_MS = 3000;

function gateway(): string | null {
  try { return new URL(process.env.GATEWAY_URL ?? "http://127.0.0.1:3000").origin; } catch { return null; }
}

async function read(path: string): Promise<{ status: number; body: unknown } | null> {
  const origin = gateway();
  if (!origin) return null;
  try {
    const response = await fetch(`${origin}/api/v1${path}`, { cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS), headers: { Accept: "application/json" } });
    const body: unknown = response.status === 200 ? await response.json() : null;
    return { status: response.status, body };
  } catch {
    return null;
  }
}

function isProduct(v: unknown): v is Product {
  const p = v as Product | null;
  return !!p && typeof p.id === "string" && typeof p.slug === "string" && typeof p.name === "string" && typeof p.sku === "string" && typeof p.priceAmount === "string" && typeof p.description === "string" && Array.isArray(p.images);
}

/** The product a /products/[slug] address names; one request per render. */
export const loadProduct = cache(async (param: string): Promise<Loaded> => {
  const named = productParam(param);
  if (!named) return { kind: "missing" };
  const result = await read(named.kind === "id" ? `/products/${named.value}` : `/products/by-slug/${named.value}`);
  if (!result) return { kind: "unavailable" };
  if (result.status === 404 || result.status === 400) return { kind: "missing" };
  if (result.status !== 200 || !isProduct(result.body)) return { kind: "unavailable" };
  return { kind: "found", product: result.body };
});

/** The product's rating for its Product data; none when Order does not answer. */
export const loadRating = cache(async (productId: string): Promise<RatingSummary | null> => {
  const result = await read(`/reviews/summary?productId=${encodeURIComponent(productId)}`);
  if (result?.status !== 200) return null;
  try {
    const items = (result.body as { items?: unknown[] }).items;
    return Array.isArray(items) && items.length ? parseSummary(items[0]) : null;
  } catch {
    return null;
  }
});

/** Every product on sale, for the sitemap: pages of 100, at most `maxPages` of them. */
export async function loadAllProducts(maxPages = 50): Promise<Pick<Product, "slug">[] | null> {
  const found: Pick<Product, "slug">[] = [];
  for (let page = 1; page <= maxPages; page += 1) {
    const result = await read(`/products?page=${page}&pageSize=100`);
    if (result?.status !== 200) return page === 1 ? null : found;
    const body = result.body as { items?: unknown[]; total?: unknown };
    if (!Array.isArray(body.items)) return page === 1 ? null : found;
    for (const item of body.items) if (isProduct(item)) found.push({ slug: item.slug });
    if (body.items.length < 100 || (typeof body.total === "number" && found.length >= body.total)) break;
  }
  return found;
}
