"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { ProductCard, ProductCardSkeleton } from "@/components/shop/product-card";
import { useCategories } from "@/components/shop/use-categories";
import { ApiError } from "@/lib/api-client";
import { fetchProducts, type PageResponse, type Product, type SortOption } from "@/lib/catalog";

const PAGE_SIZE = 12;
const SORTS: { value: SortOption; label: string }[] = [
  { value: "NEWEST", label: "Mới nhất" },
  { value: "PRICE_ASC", label: "Giá thấp đến cao" },
  { value: "PRICE_DESC", label: "Giá cao đến thấp" },
];
const DIGITS = /^\d+$/;

function readFilters(params: URLSearchParams) {
  const sort = params.get("sort");
  const page = Number(params.get("page"));
  const price = (key: string) => {
    const value = params.get(key)?.trim() ?? "";
    return DIGITS.test(value) ? value : "";
  };
  return {
    q: params.get("q")?.trim() ?? "",
    category: params.get("category") ?? "",
    min: price("min"),
    max: price("max"),
    sort: (SORTS.some((s) => s.value === sort) ? sort : "NEWEST") as SortOption,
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

  const priceForm = (place: "desktop" | "mobile") => (
          <form onSubmit={applyPrice} className={place === "desktop" ? "rounded-2xl border border-slate-200 bg-white p-4" : "pt-1"}>
            {place === "desktop" && <h2 className="text-sm font-semibold text-slate-900">Khoảng giá (₫)</h2>}
            <div className="mt-3 flex items-center gap-2">
              <label htmlFor={`${place}-min-price`} className="sr-only">Giá từ</label>
              <input id={`${place}-min-price`} inputMode="numeric" placeholder="Từ" value={min} onChange={(e) => setPriceDraft({ key, min: e.target.value, max })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20" />
              <span className="text-slate-400">–</span>
              <label htmlFor={`${place}-max-price`} className="sr-only">Giá đến</label>
              <input id={`${place}-max-price`} inputMode="numeric" placeholder="Đến" value={max} onChange={(e) => setPriceDraft({ key, min, max: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20" />
            </div>
            {priceError && <p role="alert" className="mt-2 text-xs text-rose-700">{priceError}</p>}
            <button type="submit" className="mt-3 w-full rounded-lg bg-slate-900 py-2 text-sm font-semibold text-white hover:bg-slate-800">Áp dụng</button>
          </form>
  );

  const categoryButton = (selected: boolean) =>
    `w-full rounded-lg px-3 py-2 text-left text-sm transition ${selected ? "bg-teal-50 font-semibold text-teal-800" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"}`;

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <nav aria-label="Đường dẫn" className="text-sm text-slate-500">
        <Link href="/" className="hover:text-teal-700">Trang chủ</Link>
        <span className="mx-2">/</span>
        <span className="text-slate-700">Sản phẩm</span>
      </nav>

      <div className="mt-6 grid gap-8 lg:grid-cols-[240px_1fr]">
        <aside className="hidden space-y-6 lg:block">
          <section className="rounded-2xl border border-slate-200 bg-white p-4">
            <h2 className="px-3 pb-2 text-sm font-semibold text-slate-900">Danh mục</h2>
            <ul className="space-y-0.5">
              <li><button type="button" onClick={() => update({ category: "" })} className={categoryButton(!filters.category)}>Tất cả</button></li>
              {categories.map((category) => (
                <li key={category.id}>
                  <button type="button" onClick={() => update({ category: category.id })} className={categoryButton(filters.category === category.id)}>{category.name}</button>
                </li>
              ))}
            </ul>
          </section>

          {priceForm("desktop")}

          {hasFilters && (
            <button type="button" onClick={() => { setPriceDraft(null); setPriceError(""); router.push(pathname); }} className="w-full text-sm font-medium text-slate-500 hover:text-teal-700">
              Xóa tất cả bộ lọc
            </button>
          )}
        </aside>

        <section aria-labelledby="products-title">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 id="products-title" className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
              <p className="mt-1 text-sm text-slate-500">{data ? `${data.total} sản phẩm` : " "}</p>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              Sắp xếp
              <select value={filters.sort} onChange={(e) => update({ sort: e.target.value === "NEWEST" ? "" : e.target.value })} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none">
                {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </label>
          </div>

          <details className="mt-4 rounded-2xl border border-slate-200 bg-white px-4 py-3 lg:hidden">
            <summary className="cursor-pointer text-sm font-semibold text-slate-900">Lọc theo giá{filters.min || filters.max ? " (đang lọc)" : ""}</summary>
            {priceForm("mobile")}
            {hasFilters && (
              <button type="button" onClick={() => { setPriceDraft(null); setPriceError(""); router.push(pathname); }} className="mt-3 text-sm font-medium text-slate-500 hover:text-teal-700">Xóa tất cả bộ lọc</button>
            )}
          </details>

          {current?.error ? (
            <p role="alert" className="mt-6 rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">{current.error}</p>
          ) : !loading && data && data.items.length === 0 ? (
            <div className="mt-6 rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
              <p className="font-semibold text-slate-900">Không tìm thấy sản phẩm phù hợp</p>
              <p className="mt-1 text-sm text-slate-500">Thử từ khóa khác hoặc bỏ bớt bộ lọc.</p>
            </div>
          ) : (
            <div className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-3 lg:gap-6">
              {loading || !data
                ? Array.from({ length: 6 }, (_, i) => <ProductCardSkeleton key={i} />)
                : data.items.map((product) => {
                    const category = categories.find((c) => c.id === product.categoryId);
                    return <ProductCard key={product.id} product={product} categoryName={category?.name} categorySlug={category?.slug} />;
                  })}
            </div>
          )}

          {data && totalPages > 1 && (
            <nav aria-label="Phân trang" className="mt-10 flex items-center justify-center gap-2 text-sm">
              <button type="button" disabled={filters.page <= 1} onClick={() => update({ page: String(filters.page - 1) }, false)} className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-50 disabled:opacity-40">Trước</button>
              <span className="px-3 text-slate-600">Trang {filters.page} / {totalPages}</span>
              <button type="button" disabled={filters.page >= totalPages} onClick={() => update({ page: String(filters.page + 1) }, false)} className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-50 disabled:opacity-40">Sau</button>
            </nav>
          )}
        </section>
      </div>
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
