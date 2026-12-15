"use client";

import { productPath } from "@/lib/seo";
import Link from "next/link";
import { useMessages } from "@/i18n/client";
import type { Product } from "@/lib/catalog";
import type { RatingSummary } from "@/lib/reviews";
import { availabilityLabel } from "@/lib/site";
import { PriceTag } from "./price-tag";
import { ProductVisual } from "./product-visual";
import { RatingBadge } from "./stars";

export function AvailabilityBadge({ value }: { value: string }) {
  const m = useMessages();
  const { key, tone } = availabilityLabel(value);
  const dot = { ok: "bg-ok", out: "bg-bad", muted: "bg-key-edge" }[tone];
  const color = { ok: "text-ok", out: "text-bad", muted: "text-muted" }[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium ${color}`}>
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {m.availability[key]}
    </span>
  );
}

export function ProductCard({ product, categoryName, categorySlug, rating }: { product: Product; categoryName?: string; categorySlug?: string; rating?: RatingSummary }) {
  const outOfStock = product.availability === "OUT_OF_STOCK";
  return (
    <Link href={productPath(product)} className="group flex flex-col rounded-xl">
      <div className={`relative aspect-square overflow-hidden rounded-xl bg-plate ${outOfStock ? "opacity-60" : ""}`}>
        <ProductVisual image={product.images?.[0]} name={product.name} category={categorySlug ?? categoryName} className="transition-transform duration-300 group-hover:scale-[1.03] motion-reduce:transition-none" />
      </div>
      <div className="flex flex-1 flex-col pt-3">
        <h3 className="line-clamp-2 font-sans text-[0.9375rem] font-medium leading-snug tracking-normal text-ink group-hover:text-cobalt">{product.name}</h3>
        {categoryName && <p className="mt-0.5 text-sm text-muted">{categoryName}</p>}
        <RatingBadge summary={rating} />
        <div className="mt-auto flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 pt-2">
          <PriceTag price={product.priceAmount} compareAt={product.compareAtPriceAmount} />
          <AvailabilityBadge value={product.availability} />
        </div>
      </div>
    </Link>
  );
}

export function ProductCardSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="aspect-square animate-pulse rounded-xl bg-plate" />
      <div className="space-y-2 pt-3">
        <div className="h-4 w-4/5 animate-pulse rounded bg-plate" />
        <div className="h-3 w-1/3 animate-pulse rounded bg-plate" />
        <div className="h-4 w-1/2 animate-pulse rounded bg-plate" />
      </div>
    </div>
  );
}
