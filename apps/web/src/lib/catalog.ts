/**
 * Types, validation utilities, and API client functions for the Catalog module.
 * Strictly aligned with docs/contracts/openapi.yaml.
 */

import { ApiError, apiRequest } from "./api-client";
import { DEFAULT_LOCALE, type Locale } from "@/i18n/config";
import { formatMoney } from "@/i18n/format";

export interface Category {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  isVisible: boolean;
}

export interface ProductImageItem {
  id: string;
  url: string;
  altText: string | null;
  sortOrder: number;
}

export type ProductStatus = "DRAFT" | "ACTIVE" | "DISCONTINUED";
export type Availability = "IN_STOCK" | "OUT_OF_STOCK" | "UNKNOWN";
export type SortOption = "RELEVANCE" | "NEWEST" | "PRICE_ASC" | "PRICE_DESC";

export interface Product {
  id: string;
  sku: string;
  slug: string;
  name: string;
  categoryId: string;
  description: string;
  specifications: Record<string, string>;
  priceAmount: string;
  /** Crossed-out "was" price while a reduction is shown; worked out by Catalog, never typed in. */
  compareAtPriceAmount?: string | null;
  saleEndsAt?: string | null;
  /** Admin detail only: lowest price of the last 30 days. */
  recentLowestPriceAmount?: string | null;
  currency: "VND";
  status: ProductStatus;
  /** Shown in the home page's featured shelf; set by the admin. */
  isFeatured?: boolean;
  version: number;
  images: ProductImageItem[];
  availability: Availability;
}

/** One row of search-as-you-type; no stock status, to keep each keystroke cheap. */
export interface ProductSuggestion {
  id: string;
  slug: string;
  name: string;
  priceAmount: string;
  compareAtPriceAmount?: string | null;
  currency: "VND";
  imageUrl: string | null;
}

export interface PageResponse<T> {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
}

export interface CategoryInput {
  name: string;
  slug: string;
  description?: string;
  isVisible?: boolean;
}

export interface CategoryPatch {
  name?: string;
  slug?: string;
  description?: string;
  isVisible?: boolean;
}

export interface ProductInput {
  sku: string;
  slug: string;
  name: string;
  categoryId: string;
  description: string;
  specifications?: Record<string, string>;
  priceAmount: string;
  currency?: "VND";
  status?: ProductStatus;
  isFeatured?: boolean;
}

export interface ProductPatch {
  expectedVersion: number;
  slug?: string;
  name?: string;
  categoryId?: string;
  description?: string;
  specifications?: Record<string, string>;
  priceAmount?: string;
  currency?: "VND";
  status?: ProductStatus;
  isFeatured?: boolean;
  imageIds?: string[];
}

export interface ProductQuery {
  page?: number;
  pageSize?: number;
  q?: string;
  categoryId?: string;
  minPrice?: string;
  maxPrice?: string;
  sort?: SortOption;
  status?: ProductStatus;
  featured?: boolean;
  /** `Key:Value` pairs; values of one key are alternatives. */
  specs?: string[];
}

const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const DIGITS_PATTERN = /^[0-9]+$/;

export function generateSlug(input: string): string {
  return input
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d") // i18n-ignore: slug transliteration
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-");
}

export function isValidSlug(slug: string): boolean {
  return slug.length >= 1 && slug.length <= 180 && SLUG_PATTERN.test(slug);
}

export function isValidPriceString(price: string): boolean {
  return DIGITS_PATTERN.test(price.trim());
}

/** VND for the given language; Vietnamese where a component has not passed one yet. */
const WHOLE = /^\d{1,19}$/;

/**
 * Whole percent saved, rounded down so the label never claims more than the real cut.
 * Null when there is no valid higher "was" price, or the cut is under 1%.
 */
export function discountPercent(price: string, compareAt: string | null | undefined): number | null {
  if (!compareAt || !WHOLE.test(price) || !WHOLE.test(compareAt)) return null;
  const now = BigInt(price);
  const was = BigInt(compareAt);
  if (was <= now) return null;
  const percent = Number(((was - now) * BigInt(100)) / was);
  return percent >= 1 ? percent : null;
}

export type PricePreview =
  | { kind: "unchanged" }
  | { kind: "sale"; was: string; percent: number }
  | { kind: "none"; lowest: string }
  /** Less than 30 days of price history: no reduction can be shown yet. */
  | { kind: "noHistory" };

/**
 * What a new price would show, by the same rule as Catalog: crossed out only when the new price is
 * below the lowest price of the last 30 days. Null while the typed value is not a valid price.
 */
export function pricePreview(
  typed: string,
  current: string,
  recentLowest: string | null | undefined,
): PricePreview | null {
  const value = typed.trim();
  if (!WHOLE.test(value)) return null;
  const price = BigInt(value).toString();
  if (price === current) return { kind: "unchanged" };
  if (recentLowest && WHOLE.test(recentLowest)) {
    const percent = discountPercent(price, recentLowest);
    if (BigInt(price) < BigInt(recentLowest)) {
      return percent === null ? { kind: "none", lowest: recentLowest } : { kind: "sale", was: recentLowest, percent };
    }
  }
  return recentLowest ? { kind: "none", lowest: recentLowest } : { kind: "noHistory" };
}

export function formatVND(amount: string | number, locale: Locale = DEFAULT_LOCALE): string {
  return formatMoney(amount, locale);
}

function buildQueryString(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && String(value).trim() !== "") {
      q.set(key, String(value).trim());
    }
  }
  const qs = q.toString();
  return qs ? `?${qs}` : "";
}

function authHeaders(token?: string): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// ──────────────────────────────────────────────
// Public Catalog API
// ──────────────────────────────────────────────

export async function fetchCategories(
  page = 1,
  pageSize = 50,
  signal?: AbortSignal
): Promise<PageResponse<Category>> {
  const qs = buildQueryString({ page, pageSize });
  return apiRequest<PageResponse<Category>>(`/categories${qs}`, { signal });
}

export async function fetchProducts(
  query: ProductQuery = {},
  signal?: AbortSignal
): Promise<PageResponse<Product>> {
  const qs = buildQueryString({
    page: query.page ?? 1,
    pageSize: query.pageSize ?? 20,
    q: query.q,
    categoryId: query.categoryId,
    minPrice: query.minPrice,
    maxPrice: query.maxPrice,
    sort: query.sort,
    featured: query.featured === undefined ? undefined : String(query.featured),
  });
  const specs = (query.specs ?? []).map((s) => `spec=${encodeURIComponent(s)}`).join("&");
  const tail = specs ? `${qs ? "&" : "?"}${specs}` : "";
  return apiRequest<PageResponse<Product>>(`/products${qs}${tail}`, { signal });
}

export async function fetchSuggestions(q: string, signal?: AbortSignal): Promise<ProductSuggestion[]> {
  const page = await apiRequest<{ items: ProductSuggestion[] }>(`/products/suggest${buildQueryString({ q })}`, { signal });
  return page.items;
}

export async function fetchProductDetail(id: string, signal?: AbortSignal): Promise<Product> {
  return apiRequest<Product>(`/products/${id}`, { signal });
}

/** By the readable address; a slug the product had before also finds it. */
export async function fetchProductBySlug(slug: string, signal?: AbortSignal): Promise<Product> {
  if (!isValidSlug(slug)) throw new ApiError("Product not found", "NOT_FOUND", 404);
  return apiRequest<Product>(`/products/by-slug/${slug}`, { signal });
}

// ──────────────────────────────────────────────
// Admin Catalog API
// ──────────────────────────────────────────────

export async function fetchAdminCategories(
  token?: string,
  page = 1,
  pageSize = 50,
  signal?: AbortSignal
): Promise<PageResponse<Category>> {
  const qs = buildQueryString({ page, pageSize });
  return apiRequest<PageResponse<Category>>(`/admin/categories${qs}`, {
    headers: authHeaders(token),
    signal,
  });
}

export async function createAdminCategory(
  data: CategoryInput,
  token?: string
): Promise<Category> {
  return apiRequest<Category>("/admin/categories", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(token),
    },
    body: JSON.stringify(data),
  });
}

export async function patchAdminCategory(
  id: string,
  data: CategoryPatch,
  token?: string
): Promise<Category> {
  return apiRequest<Category>(`/admin/categories/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(token),
    },
    body: JSON.stringify(data),
  });
}

export async function fetchAdminProducts(
  token?: string,
  query: ProductQuery = {},
  signal?: AbortSignal
): Promise<PageResponse<Product>> {
  const qs = buildQueryString({
    page: query.page ?? 1,
    pageSize: query.pageSize ?? 20,
    q: query.q,
    categoryId: query.categoryId,
    minPrice: query.minPrice,
    maxPrice: query.maxPrice,
    sort: query.sort,
    status: query.status,
  });
  return apiRequest<PageResponse<Product>>(`/admin/products${qs}`, {
    headers: authHeaders(token),
    signal,
  });
}

export async function fetchAdminProductDetail(
  id: string,
  token?: string,
  signal?: AbortSignal
): Promise<Product> {
  return apiRequest<Product>(`/admin/products/${id}`, {
    headers: authHeaders(token),
    signal,
  });
}

export async function createAdminProduct(
  data: ProductInput,
  token?: string
): Promise<Product> {
  return apiRequest<Product>("/admin/products", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(token),
    },
    body: JSON.stringify({
      currency: "VND",
      status: "DRAFT",
      ...data,
    }),
  });
}

export async function patchAdminProduct(
  id: string,
  data: ProductPatch,
  token?: string
): Promise<Product> {
  return apiRequest<Product>(`/admin/products/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(token),
    },
    body: JSON.stringify(data),
  });
}

export async function uploadProductImage(
  productId: string,
  file: File,
  altText?: string,
  token?: string
): Promise<ProductImageItem> {
  const formData = new FormData();
  formData.append("file", file);
  if (altText && altText.trim()) {
    formData.append("altText", altText.trim());
  }
  return apiRequest<ProductImageItem>(`/admin/products/${productId}/images`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
}

export async function deleteProductImage(
  productId: string,
  imageId: string,
  token?: string
): Promise<void> {
  return apiRequest<void>(`/admin/products/${productId}/images/${imageId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}
