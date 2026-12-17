"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { ProductCard, ProductCardSkeleton } from "@/components/shop/product-card";
import { ChosenSpecs, SpecFilters } from "@/components/shop/spec-filters";
import { useRatings } from "@/components/shop/stars";
import { useCategories } from "@/components/shop/use-categories";
import { useMessages } from "@/i18n/client";
import { clientErrorText } from "@/i18n/errors";
import { fetchProducts, type PageResponse, type Product, type SortOption } from "@/lib/catalog";
import { fetchFacets, readSpecs, specParam, toggleSpec, withSpecs, type SpecChoice, type SpecFacet } from "@/lib/specs";

const PAGE_SIZE = 16;
const SORTS: SortOption[] = ["RELEVANCE", "NEWEST", "PRICE_ASC", "PRICE_DESC"];
const DIGITS = /^\d+$/;

function readFilters(params: URLSearchParams) {
  const q = params.get("q")?.trim() ?? "";
  // Relevance only means something for a search; it is then the default order.
  const defaultSort: SortOption = q ? "RELEVANCE" : "NEWEST";
  const sort = params.get("sort");
  const known = SORTS.some((s) => s === sort) && (q || sort !== "RELEVANCE");
  const page = Number(params.get("page"));
  const price = (key: string) => {
    const value = params.get(key)?.trim() ?? "";
    return DIGITS.test(value) ? value : "";
  };
  return {
    q,
    category: params.get("category") ?? "",
    min: price("min"),
    max: price("max"),
    sort: (known ? sort : defaultSort) as SortOption,
    defaultSort,
    specs: readSpecs(params),
    page: Number.isInteger(page) && page > 1 ? page : 1,
  };
}

type PriceError = "notInteger" | "range" | null;

function ProductsView() {
  const m = useMessages();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const categories = useCategories();
  const filters = readFilters(params);
  const key = params.toString();

  // error: the server's own message, or "" for our generic one (worded at render time).
  const [result, setResult] = useState<{ key: string; data?: PageResponse<Product>; error?: { cause: unknown } } | null>(null);
  const [priceDraft, setPriceDraft] = useState<{ key: string; min: string; max: string } | null>(null);
  const [priceError, setPriceError] = useState<PriceError>(null);
  const min = priceDraft?.key === key ? priceDraft.min : filters.min;
  const max = priceDraft?.key === key ? priceDraft.max : filters.max;

  useEffect(() => {
    const controller = new AbortController();
    const f = readFilters(new URLSearchParams(key));
    fetchProducts(
      {
        page: f.page,
        pageSize: PAGE_SIZE,
        q: f.q || undefined,
        categoryId: f.category || undefined,
        minPrice: f.min || undefined,
        maxPrice: f.max || undefined,
        sort: f.sort,
        specs: f.specs.map(specParam),
      },
      controller.signal,
    )
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setResult({ key, error: { cause: err } });
        }
      });
    return () => controller.abort();
  }, [key]);

  // The values to filter on depend on what else is filtered, not on the spec choices.
  const facetKey = JSON.stringify([filters.q, filters.category, filters.min, filters.max]);
  const [facets, setFacets] = useState<{ key: string; items: SpecFacet[] } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const [q, categoryId, minPrice, maxPrice] = JSON.parse(facetKey) as string[];
    fetchFacets({ q, categoryId, minPrice, maxPrice }, controller.signal)
      .then((items) => { if (!controller.signal.aborted) setFacets({ key: facetKey, items }); })
      .catch(() => { if (!controller.signal.aborted) setFacets({ key: facetKey, items: [] }); });
    return () => controller.abort();
  }, [facetKey]);
  // Kept while the next ones load, so the column does not jump.
  const facetItems = facets?.items ?? [];

  // Ticked at once; the address (and the list) follow.
  const [specDraft, setSpecDraft] = useState<{ key: string; specs: SpecChoice[] } | null>(null);
  const chosen = specDraft?.key === key ? specDraft.specs : filters.specs;
  function toggle(specKey: string, value: string) {
    const specs = toggleSpec(chosen, specKey, value);
    setSpecDraft({ key, specs });
    const next = withSpecs(params, specs);
    next.delete("page");
    const query = next.toString();
    router.push(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  function update(changes: Record<string, string>, resetPage = true) {
    const next = new URLSearchParams(params.toString());
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    if (resetPage) next.delete("page");
    const query = next.toString();
    router.push(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  function applyPrice(event: FormEvent) {
    event.preventDefault();
    const lo = min.trim();
    const hi = max.trim();
    if ((lo && !DIGITS.test(lo)) || (hi && !DIGITS.test(hi))) { setPriceError("notInteger"); return; }
    if (lo && hi && Number(lo) > Number(hi)) { setPriceError("range"); return; }
    setPriceError(null);
    update({ min: lo, max: hi });
  }

  const current = result?.key === key ? result : null;
  const loading = current === null;
  const data = current?.data;
  const ratings = useRatings(data?.items.map((p) => p.id) ?? []);
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const activeCategory = categories.find((c) => c.id === filters.category);
  const title = filters.q ? m.products.resultsFor(filters.q) : activeCategory?.name ?? m.products.all;
  const hasFilters = Boolean(filters.q || filters.category || filters.min || filters.max || filters.specs.length);

  function clearAll() {
    setPriceDraft(null);
    setSpecDraft(null);
    setPriceError(null);
    router.push(pathname);
  }

  return (
    <main className="mx-auto max-w-6xl px-4 pb-4 pt-5 sm:px-6">
      <nav aria-label={m.nav.breadcrumb} className="text-sm text-muted">
        <Link href="/" className="hover:text-cobalt">{m.nav.home}</Link>
        <span aria-hidden="true" className="mx-2">/</span>
        <span className="text-ink-soft">{m.nav.products}</span>
      </nav>

      <section aria-labelledby="products-title" className="mt-4">
        <div className="store-block p-4 sm:p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <h1 id="products-title" className="text-2xl font-bold text-ink sm:text-3xl">{title}</h1>
          <p className="text-sm tabular-nums text-muted">{data ? m.products.count(data.total) : "\u00a0"}</p>
        </div>

        <div className="mt-4 flex flex-wrap items-end gap-x-6 gap-y-4 border-t border-rule pt-4">
          <form onSubmit={applyPrice} className="flex flex-wrap items-end gap-2" aria-describedby={priceError ? "price-error" : undefined}>
            <fieldset className="flex items-end gap-2">
              <legend className="mb-1.5 text-sm font-medium text-ink-soft">{m.products.priceLegend}</legend>
              <label htmlFor="min-price" className="sr-only">{m.products.priceFrom}</label>
              <input id="min-price" inputMode="numeric" placeholder={m.products.from} value={min} onChange={(e) => setPriceDraft({ key, min: e.target.value, max })} className="field mt-0 h-10 w-28 py-0 text-sm" />
              <span aria-hidden="true" className="pb-2 text-muted">–</span>
              <label htmlFor="max-price" className="sr-only">{m.products.priceTo}</label>
              <input id="max-price" inputMode="numeric" placeholder={m.products.to} value={max} onChange={(e) => setPriceDraft({ key, min, max: e.target.value })} className="field mt-0 h-10 w-28 py-0 text-sm" />
            </fieldset>
            <button type="submit" className="btn-secondary h-10 py-0">{m.products.apply}</button>
          </form>
          {hasFilters && (
            <button type="button" onClick={clearAll} className="text-link h-10 text-sm">{m.products.clearFilters}</button>
          )}
          <label className="ml-auto flex flex-col text-sm font-medium text-ink-soft">
            {m.products.sort}
            <select value={filters.sort} onChange={(e) => update({ sort: e.target.value === filters.defaultSort ? "" : e.target.value })} className="field mt-1.5 h-10 w-48 py-0 text-sm">
              {SORTS.filter((s) => filters.q || s !== "RELEVANCE").map((s) => <option key={s} value={s}>{m.products.sorts[s]}</option>)}
            </select>
          </label>
          {priceError && <p id="price-error" role="alert" className="w-full text-sm text-bad">{priceError === "range" ? m.products.priceRange : m.products.priceNotInteger}</p>}
        </div>
        </div>

        <div className={facetItems.length ? "mt-5 grid gap-5 lg:grid-cols-[14rem_1fr]" : ""}>
        <SpecFilters facets={facetItems} chosen={chosen} onToggle={toggle} />
        <div className="min-w-0">
        {chosen.length > 0 && <div className={facetItems.length ? "mb-4" : "mt-5"}><ChosenSpecs chosen={chosen} onToggle={toggle} /></div>}
        {current?.error !== undefined ? (
          <p role="alert" className={`alert-error ${facetItems.length ? "" : "mt-5"}`}>{clientErrorText(current.error.cause, m) ?? m.products.loadFailed}</p>
        ) : !loading && data && data.items.length === 0 ? (
          <div className={`${facetItems.length ? "" : "mt-5"} store-block px-6 py-14 text-center`}>
            <p className="font-display text-xl font-bold text-ink">{m.products.emptyTitle}</p>
            <p className="mt-2 text-sm text-ink-soft">{m.products.emptyText}</p>
            {hasFilters && <button type="button" onClick={clearAll} className="btn-secondary mt-6">{m.products.clearFilters}</button>}
          </div>
        ) : (
          <div className={`grid grid-cols-2 gap-3 md:grid-cols-3 ${facetItems.length ? "lg:grid-cols-4" : "mt-5 lg:grid-cols-5"}`}>
            {loading || !data
              ? Array.from({ length: 8 }, (_, i) => <ProductCardSkeleton key={i} />)
              : data.items.map((product) => {
                  const category = categories.find((c) => c.id === product.categoryId);
                  return <ProductCard key={product.id} product={product} categoryName={filters.category ? undefined : category?.name} categorySlug={category?.slug} rating={ratings.get(product.id)} />;
                })}
          </div>
        )}

        {data && totalPages > 1 && (
          <nav aria-label={m.products.pagination} className="store-block mt-5 flex items-center justify-center gap-3 p-3 text-sm">
            <button type="button" disabled={filters.page <= 1} onClick={() => update({ page: String(filters.page - 1) }, false)} className="btn-secondary py-2">{m.products.previous}</button>
            <span className="px-2 tabular-nums text-ink-soft">{m.products.pageOf(filters.page, totalPages)}</span>
            <button type="button" disabled={filters.page >= totalPages} onClick={() => update({ page: String(filters.page + 1) }, false)} className="btn-secondary py-2">{m.products.next}</button>
          </nav>
        )}
        </div>
        </div>
      </section>
    </main>
  );
}

export default function ProductsPage() {
  return (
    <Suspense fallback={null}>
      <ProductsView />
    </Suspense>
  );
}
