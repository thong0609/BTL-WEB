import Link from "next/link";
import type { Product } from "@/lib/catalog";
import { formatVND } from "@/lib/catalog";
import { availabilityLabel } from "@/lib/site";
import { ProductVisual } from "./product-visual";

export function AvailabilityBadge({ value }: { value: string }) {
  const { text, tone } = availabilityLabel(value);
  const styles = {
    ok: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
    out: "bg-rose-50 text-rose-700 ring-rose-600/20",
    muted: "bg-slate-100 text-slate-600 ring-slate-500/20",
  }[tone];
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${styles}`}>{text}</span>;
}

export function ProductCard({ product, categoryName, categorySlug }: { product: Product; categoryName?: string; categorySlug?: string }) {
  const outOfStock = product.availability === "OUT_OF_STOCK";
  return (
    <Link
      href={`/products/${product.id}`}
      className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white transition hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-lg hover:shadow-slate-200/60"
    >
      <div className={`relative aspect-[4/3] overflow-hidden ${outOfStock ? "opacity-60" : ""}`}>
        <ProductVisual image={product.images?.[0]} name={product.name} category={categorySlug ?? categoryName} className="transition duration-300 group-hover:scale-[1.03]" />
      </div>
      <div className="flex flex-1 flex-col p-4">
        {categoryName && <p className="text-xs font-medium text-slate-500">{categoryName}</p>}
        <h3 className="mt-1 line-clamp-2 min-h-[2.5rem] text-sm font-semibold leading-5 text-slate-900 group-hover:text-teal-700">{product.name}</h3>
        <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-4">
          <span className="text-lg font-bold text-slate-900">{formatVND(product.priceAmount)}</span>
          <AvailabilityBadge value={product.availability} />
        </div>
      </div>
    </Link>
  );
}

export function ProductCardSkeleton() {
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white" aria-hidden="true">
      <div className="aspect-[4/3] animate-pulse bg-slate-100" />
      <div className="space-y-3 p-4">
        <div className="h-3 w-1/3 animate-pulse rounded bg-slate-100" />
        <div className="h-4 w-4/5 animate-pulse rounded bg-slate-100" />
        <div className="h-5 w-1/2 animate-pulse rounded bg-slate-100" />
      </div>
    </div>
  );
}
