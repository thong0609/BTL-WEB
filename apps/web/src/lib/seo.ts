import type { Product } from "./catalog";
import type { RatingSummary } from "./reviews";

/**
 * Search engines (SEO): readable product links, page descriptions and Product data.
 * Pure functions, so the server page, the sitemap and the tests share them.
 */

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** The shop's public address, for canonical links, the sitemap and shared previews. */
export function siteOrigin(value = process.env.SITE_URL): string {
  try {
    const url = new URL(value ?? "");
    if ((url.protocol === "http:" || url.protocol === "https:") && !url.username && !url.password && url.pathname === "/" && !url.search && !url.hash) return url.origin;
  } catch { /* fall through */ }
  return "http://localhost:3100";
}

/** What a /products/[slug] address names: a slug, an older id link, or nothing valid. */
export function productParam(value: string): { kind: "slug" | "id"; value: string } | null {
  let text: string;
  try { text = decodeURIComponent(value); } catch { return null; }
  if (UUID.test(text)) return { kind: "id", value: text.toLowerCase() };
  if (text.length <= 180 && SLUG.test(text)) return { kind: "slug", value: text };
  return null;
}

export const productPath = (product: Pick<Product, "slug">) => `/products/${product.slug}`;

/** A one-line summary of at most `max` characters, cut at a word. */
export function metaDescription(text: string, fallback: string, max = 160): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (!flat) return fallback;
  if (flat.length <= max) return flat;
  const cut = flat.slice(0, max - 1);
  const space = cut.lastIndexOf(" ");
  return `${(space > max / 2 ? cut.slice(0, space) : cut).replace(/[\s,.;:–-]+$/, "")}…`;
}

const absolute = (url: string, origin: string) => new URL(url, origin).toString();

/** schema.org Product for the page (offer, stock, and rating when it has reviews). */
export function productJsonLd(product: Product, origin: string, rating?: RatingSummary | null): Record<string, unknown> {
  const data: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: product.name,
    sku: product.sku,
    url: absolute(productPath(product), origin),
    offers: {
      "@type": "Offer",
      price: product.priceAmount,
      priceCurrency: product.currency,
      url: absolute(productPath(product), origin),
      itemCondition: "https://schema.org/NewCondition",
      ...(product.availability === "IN_STOCK" ? { availability: "https://schema.org/InStock" } : product.availability === "OUT_OF_STOCK" ? { availability: "https://schema.org/OutOfStock" } : {}),
    },
  };
  if (product.description.trim()) data.description = product.description.trim();
  if (product.images.length) data.image = product.images.map((image) => absolute(image.url, origin));
  if (rating && rating.count > 0 && rating.average) {
    data.aggregateRating = { "@type": "AggregateRating", ratingValue: rating.average, reviewCount: rating.count, bestRating: 5, worstRating: 1 };
  }
  return data;
}

/** JSON for a <script type="application/ld+json">: nothing in it can close the script tag. */
export function jsonLdText(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c").replace(/>/g, "\\u003e").replace(/&/g, "\\u0026").replace(/\u2028/g, "\\u2028").replace(/\u2029/g, "\\u2029");
}

/** Pages only for the signed-in or the staff: kept out of search results. */
export const PRIVATE_PATHS = ["/admin", "/account", "/checkout", "/orders", "/track", "/login", "/register", "/forgot-password", "/reset-password", "/verify-email"] as const;
