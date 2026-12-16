import { apiRequest } from "./api-client";

/** Filtering the product list by specification values (`spec=Key:Value`, split at the first colon). */

export const SPEC_FILTERS_MAX = 10;
/** Names the admin form suggests, stored with the products (data, not interface text), so they are filtered alike. */
export const COMMON_SPEC_KEYS = ["Hãng", "Kết nối", "DPI", "Switch", "Layout", "Dung lượng", "Pin", "Bảo hành"] as const; // i18n-ignore

export interface SpecChoice { key: string; value: string }
export interface SpecFacet { key: string; values: { value: string; count: number }[] }

export function specParam({ key, value }: SpecChoice): string {
  return `${key}:${value}`;
}

export function parseSpecParam(raw: string): SpecChoice | null {
  const at = raw.indexOf(":");
  if (at < 0) return null;
  const key = raw.slice(0, at).trim();
  const value = raw.slice(at + 1).trim();
  return key && value && key.length <= 100 && value.length <= 500 ? { key, value } : null;
}

/** The choices in a query string, valid and unique, at most SPEC_FILTERS_MAX. */
export function readSpecs(params: URLSearchParams): SpecChoice[] {
  const seen = new Set<string>();
  const out: SpecChoice[] = [];
  for (const raw of params.getAll("spec")) {
    const choice = parseSpecParam(raw);
    if (!choice || seen.has(specParam(choice))) continue;
    seen.add(specParam(choice));
    out.push(choice);
  }
  return out.slice(0, SPEC_FILTERS_MAX);
}

export function hasSpec(choices: SpecChoice[], key: string, value: string): boolean {
  return choices.some((c) => c.key === key && c.value === value);
}

/** Adds the choice, or takes it away when it is there; past the limit nothing is added. */
export function toggleSpec(choices: SpecChoice[], key: string, value: string): SpecChoice[] {
  if (hasSpec(choices, key, value)) return choices.filter((c) => !(c.key === key && c.value === value));
  return choices.length >= SPEC_FILTERS_MAX ? choices : [...choices, { key, value }];
}

/** Puts the choices in the query as repeated `spec`, in place of those it had. */
export function withSpecs(params: URLSearchParams, choices: SpecChoice[]): URLSearchParams {
  const next = new URLSearchParams(params.toString());
  next.delete("spec");
  for (const choice of choices) next.append("spec", specParam(choice));
  return next;
}

export interface FacetQuery { q?: string; categoryId?: string; minPrice?: string; maxPrice?: string }

export async function fetchFacets(query: FacetQuery, signal?: AbortSignal): Promise<SpecFacet[]> {
  const qs = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) if (value) qs.set(name, value);
  const text = qs.toString();
  const body = await apiRequest<{ items?: unknown }>(`/products/facets${text ? `?${text}` : ""}`, { signal });
  return Array.isArray(body.items) ? body.items.filter(isFacet) : [];
}

function isFacet(item: unknown): item is SpecFacet {
  if (typeof item !== "object" || item === null) return false;
  const { key, values } = item as Record<string, unknown>;
  return typeof key === "string" && Array.isArray(values)
    && values.every((v) => typeof v === "object" && v !== null && typeof (v as Record<string, unknown>).value === "string" && Number.isInteger((v as Record<string, unknown>).count));
}
