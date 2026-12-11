"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { ProductCard, ProductCardSkeleton } from "@/components/shop/product-card";
import { useCategories } from "@/components/shop/use-categories";
import { ApiError } from "@/lib/api-client";
import { fetchProducts, type PageResponse, type Product, type SortOption } from "@/lib/catalog";

const PAGE_SIZE = 16;
const SORTS: { value: SortOption; label: string }[] = [
  { value: "RELEVANCE", label: "Liên quan nhất" },
  { value: "NEWEST", label: "Mới nhất" },
  { value: "PRICE_ASC", label: "Giá thấp đến cao" },
  { value: "PRICE_DESC", label: "Giá cao đến thấp" },
];
const DIGITS = /^\d+$/;

function readFilters(params: URLSearchParams) {
  const q = params.get("q")?.trim() ?? "";
  // Relevance only means something for a search; it is then the default order.
  const defaultSort: SortOption = q ? "RELEVANCE" : "NEWEST";
  const sort = params.get("sort");
  const known = SORTS.some((s) => s.value === sort) && (q || sort !== "RELEVANCE");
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
    page: Number.isInteger(page) && page > 1 ? page : 1,
  };
}

function ProductsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const categories = useCategories();
  const filters = readFilters(params);
  const key = params.toString();

  const [result, setResult] = useState<{ key: string; data?: PageResponse<Product>; error?: string } | null>(null);
  const [priceDraft, setPriceDraft] = useState<{ key: string; min: string; max: string } | null>(null);
  const [priceError, setPriceError] = useState("");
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
      },
      controller.signal,
    )
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setResult({ key, error: err instanceof ApiError ? err.message : "Không thể tải danh sách sản phẩm." });
        }
      });
    return () => controller.abort();
  }, [key]);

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
    if ((lo && !DIGITS.test(lo)) || (hi && !DIGITS.test(hi))) { setPriceError("Giá phải là số nguyên không âm."); return; }
    if (lo && hi && Number(lo) > Number(hi)) { setPriceError("Giá tối thiểu không được lớn hơn giá tối đa."); return; }
    setPriceError("");
    update({ min: lo, max: hi });
  }

  const current = result?.key === key ? result : null;
  const loading = current === null;
  const data = current?.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const activeCategory = categories.find((c) => c.id === filters.category);
  const title = filters.q ? `Kết quả cho “${filters.q}”` : activeCategory?.name ?? "Tất cả sản phẩm";
  const hasFilters = Boolean(filters.q || filters.category || filters.min || filters.max);

  function clearAll() {
    setPriceDraft(null);
    setPriceError("");
    router.push(pathname);
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <nav aria-label="Đường dẫn" className="text-sm text-muted">
        <Link href="/" className="hover:text-cobalt">Trang chủ</Link>
        <span aria-hidden="true" className="mx-2">/</span>
        <span className="text-ink-soft">Sản phẩm</span>
      </nav>

      <section aria-labelledby="products-title" className="mt-4">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <h1 id="products-title" className="text-3xl font-bold text-ink sm:text-4xl">{title}</h1>
          <p className="text-sm tabular-nums text-muted">{data ? `${data.total} sản phẩm` : "\u00a0"}</p>
        </div>

        <div className="mt-6 flex flex-wrap items-end gap-x-6 gap-y-4 border-y border-rule py-4">
          <form onSubmit={applyPrice} className="flex flex-wrap items-end gap-2" aria-describedby={priceError ? "price-error" : undefined}>
            <fieldset className="flex items-end gap-2">
              <legend className="mb-1.5 text-sm font-medium text-ink-soft">Khoảng giá (₫)</legend>
              <label htmlFor="min-price" className="sr-only">Giá từ</label>
              <input id="min-price" inputMode="numeric" placeholder="Từ" value={min} onChange={(e) => setPriceDraft({ key, min: e.target.value, max })} className="field mt-0 h-10 w-28 py-0 text-sm" />
              <span aria-hidden="true" className="pb-2 text-muted">–</span>
              <label htmlFor="max-price" className="sr-only">Giá đến</label>
              <input id="max-price" inputMode="numeric" placeholder="Đến" value={max} onChange={(e) => setPriceDraft({ key, min, max: e.target.value })} className="field mt-0 h-10 w-28 py-0 text-sm" />
            </fieldset>
            <button type="submit" className="btn-secondary h-10 py-0">Áp dụng</button>
          </form>
          {hasFilters && (
            <button type="button" onClick={clearAll} className="text-link h-10 text-sm">Xóa bộ lọc</button>
          )}
          <label className="ml-auto flex flex-col text-sm font-medium text-ink-soft">
            Sắp xếp
            <select value={filters.sort} onChange={(e) => update({ sort: e.target.value === filters.defaultSort ? "" : e.target.value })} className="field mt-1.5 h-10 w-48 py-0 text-sm">
              {SORTS.filter((s) => filters.q || s.value !== "RELEVANCE").map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </label>
          {priceError && <p id="price-error" role="alert" className="w-full text-sm text-bad">{priceError}</p>}
        </div>

        {current?.error ? (
          <p role="alert" className="alert-error mt-8">{current.error}</p>
        ) : !loading && data && data.items.length === 0 ? (
          <div className="mt-8 rounded-[10px] border border-dashed border-key-edge bg-white px-6 py-14 text-center">
            <p className="font-display text-xl font-bold text-ink">Không có sản phẩm phù hợp</p>
            <p className="mt-2 text-sm text-ink-soft">Thử từ khóa ngắn hơn hoặc nới khoảng giá.</p>
            {hasFilters && <button type="button" onClick={clearAll} className="btn-secondary mt-6">Xóa bộ lọc</button>}
          </div>
        ) : (
          <div className="mt-8 grid grid-cols-2 gap-x-5 gap-y-10 md:grid-cols-3 lg:grid-cols-4">
            {loading || !data
              ? Array.from({ length: 8 }, (_, i) => <ProductCardSkeleton key={i} />)
              : data.items.map((product) => {
                  const category = categories.find((c) => c.id === product.categoryId);
                  return <ProductCard key={product.id} product={product} categoryName={filters.category ? undefined : category?.name} categorySlug={category?.slug} />;
                })}
          </div>
        )}

        {data && totalPages > 1 && (
          <nav aria-label="Phân trang" className="mt-12 flex items-center justify-center gap-3 text-sm">
            <button type="button" disabled={filters.page <= 1} onClick={() => update({ page: String(filters.page - 1) }, false)} className="btn-secondary py-2">Trang trước</button>
            <span className="px-2 tabular-nums text-ink-soft">Trang {filters.page} / {totalPages}</span>
            <button type="button" disabled={filters.page >= totalPages} onClick={() => update({ page: String(filters.page + 1) }, false)} className="btn-secondary py-2">Trang sau</button>
          </nav>
        )}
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
