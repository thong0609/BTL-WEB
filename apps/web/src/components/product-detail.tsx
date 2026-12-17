"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AddToCart } from "@/components/add-to-cart";
import { ProductQuestions } from "@/components/product-questions";
import { ProductReviews } from "@/components/product-reviews";
import { RelatedShelves } from "@/components/shop/related-shelves";
import { RatingBadge } from "@/components/shop/stars";
import type { RatingSummary } from "@/lib/reviews";
import { PriceTag } from "@/components/shop/price-tag";
import { AvailabilityBadge } from "@/components/shop/product-card";
import { ProductVisual } from "@/components/shop/product-visual";
import { useMessages } from "@/i18n/client";
import { ApiError } from "@/lib/api-client";
import { clientErrorText } from "@/i18n/errors";
import {
  Category,
  Product,
  fetchCategories,
  fetchProductBySlug,
  fetchProductDetail,
} from "@/lib/catalog";
import { rememberViewed } from "@/lib/home";
import { productPath } from "@/lib/seo";

type Lookup = { kind: "slug" | "id"; value: string };

/**
 * A product's page. The server passes the product it read (SEO); when it could not, the
 * browser reads it here, by slug or by an older id link, and shows the current address.
 */
export function ProductDetail({ initial, lookup }: { initial?: Product; lookup: Lookup }) {
  const m = useMessages();
  const [product, setProduct] = useState<Product | null>(initial ?? null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [activeImageIdx, setActiveImageIdx] = useState(0);
  const [rating, setRating] = useState<RatingSummary | undefined>(undefined);
  const [loading, setLoading] = useState(!initial);
  // The failure, worded at render time; the server's own text is not shown.
  const [error, setError] = useState<{ cause: unknown } | null>(null);

  const { kind, value } = lookup;
  const given = initial ?? null;
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      given ?? (kind === "id" ? fetchProductDetail(value, controller.signal) : fetchProductBySlug(value, controller.signal)),
      fetchCategories(1, 100, controller.signal).catch(() => ({ items: [] })),
    ])
      .then(([prod, catRes]) => {
        if (!controller.signal.aborted) {
          // An older link: show the product's current address without loading the page again.
          if (window.location.pathname !== productPath(prod)) window.history.replaceState(null, "", productPath(prod));
          setProduct(prod);
          rememberViewed(prod.id);
          setCategories(catRes.items);
          setActiveImageIdx(0);
          setError(null);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError({ cause: err });
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [given, kind, value]);

  const category = categories.find((c) => c.id === product?.categoryId);

  const image = product?.images?.[activeImageIdx] ?? product?.images?.[0];
  const specs = product ? Object.entries(product.specifications ?? {}) : [];

  const crumb = "hover:text-cobalt";

  return (
    <main className="mx-auto max-w-6xl px-4 pb-4 pt-5 sm:px-6">
      <nav aria-label={m.nav.breadcrumb} className="text-sm text-muted">
        <Link href="/" className={crumb}>{m.nav.home}</Link>
        <span aria-hidden="true" className="mx-2">/</span>
        <Link href="/products" className={crumb}>{m.nav.products}</Link>
        {category && (
          <>
            <span aria-hidden="true" className="mx-2">/</span>
            <Link href={`/products?category=${category.id}`} className={crumb}>{category.name}</Link>
          </>
        )}
      </nav>

      {loading ? (
        <div className="store-block mt-4 grid gap-8 p-4 sm:p-6 md:grid-cols-[5fr_6fr]" aria-hidden="true">
          <div className="aspect-square animate-pulse rounded-lg bg-plate" />
          <div className="space-y-4">
            <div className="h-9 w-3/4 animate-pulse rounded bg-plate" />
            <div className="h-10 w-1/3 animate-pulse rounded bg-plate" />
            <div className="h-28 animate-pulse rounded bg-plate" />
          </div>
        </div>
      ) : error !== null || !product ? (
        <div className="mx-auto mt-12 max-w-lg rounded-[10px] border border-rule bg-white p-10 text-center">
          <h1 className="text-2xl font-bold text-ink">{m.product.notFound}</h1>
          <p className="mt-2 text-sm text-ink-soft">{error === null || (error.cause instanceof ApiError && error.cause.status === 404) ? m.product.notFoundText : clientErrorText(error.cause, m) ?? m.product.loadFailed}</p>
          <Link href="/products" className="btn-primary mt-6">{m.product.browseOthers}</Link>
        </div>
      ) : (
        <>
          <div className="store-block mt-4 grid gap-8 p-4 sm:p-6 md:grid-cols-[5fr_6fr] lg:gap-10">
            <div>
              <div className="aspect-square overflow-hidden rounded-lg border border-rule bg-plate">
                <ProductVisual image={image} name={product.name} category={category?.slug} size={720} priority />
              </div>
              {product.images.length > 1 && (
                <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
                  {product.images.map((img, idx) => (
                    <button
                      key={img.id}
                      type="button"
                      aria-label={m.product.viewImage(idx + 1)}
                      aria-pressed={idx === activeImageIdx}
                      onClick={() => setActiveImageIdx(idx)}
                      className={`h-18 w-18 shrink-0 overflow-hidden rounded-md border-2 bg-plate ${idx === activeImageIdx ? "border-cobalt" : "border-rule opacity-75 hover:opacity-100"}`}
                    >
                      <Image src={img.url} alt={img.altText || m.product.image(idx + 1)} width={80} height={80} unoptimized className="h-full w-full object-cover" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h1 className="text-balance text-2xl font-bold leading-tight text-ink sm:text-3xl">{product.name}</h1>
              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                {rating && rating.count > 0 && <a href="#reviews" className="inline-block hover:text-cobalt [&>p]:mt-0"><RatingBadge summary={rating} /></a>}
                <AvailabilityBadge value={product.availability} />
                <span>{m.product.sku(product.sku)}</span>
              </div>
              <div className="mt-5 rounded-lg bg-alu px-5 py-4">
                <p><PriceTag price={product.priceAmount} compareAt={product.compareAtPriceAmount} size="lg" /></p>
                {product.saleEndsAt && product.compareAtPriceAmount ? (
                  <p className="mt-1 text-sm text-muted">{m.price.lowestBefore}</p>
                ) : null}
              </div>

              <div className="mt-6">
                <AddToCart
                  productId={product.id}
                  unavailableReason={
                    product.status !== "ACTIVE"
                      ? m.product.notForSale
                      : product.availability === "OUT_OF_STOCK"
                        ? m.product.outOfStock
                        : null
                  }
                />
              </div>

              <dl className="mt-6 grid gap-3 rounded-lg border border-cobalt/20 bg-cobalt-wash/60 p-4 text-sm sm:grid-cols-2">
                <div className="flex gap-3">
                  <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-cobalt">
                    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="6" width="18" height="12" rx="2" /><circle cx="12" cy="12" r="2.5" /></svg>
                  </span>
                  <div>
                    <dt className="font-semibold text-ink">{m.product.codTitle}</dt>
                    <dd className="mt-0.5 text-ink-soft">{m.product.codText}</dd>
                  </div>
                </div>
                <div className="flex gap-3">
                  <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-cobalt">
                    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7" /><circle cx="7" cy="17.5" r="1.8" /><circle cx="17" cy="17.5" r="1.8" /></svg>
                  </span>
                  <div>
                    <dt className="font-semibold text-ink">{m.product.feeTitle}</dt>
                    <dd className="mt-0.5 text-ink-soft">{m.product.feeText}</dd>
                  </div>
                </div>
              </dl>
              <p className="mt-4 text-sm">
                <Link href="/policies/returns" className="text-link">{m.product.returnsLink}</Link>
              </p>
            </div>
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-[7fr_5fr]">
            <section className="store-block p-5 sm:p-6">
              <h2 className="text-xl font-bold text-ink">{m.product.description}</h2>
              <p className="mt-4 max-w-prose whitespace-pre-line leading-7 text-ink-soft">{product.description || m.product.noDescription}</p>
            </section>
            {specs.length > 0 && (
              <section className="store-block self-start p-5 sm:p-6">
                <h2 className="text-xl font-bold text-ink">{m.product.specifications}</h2>
                <dl className="mt-4 overflow-hidden rounded-lg border border-rule text-sm">
                  {specs.map(([k, v]) => (
                    <div key={k} className="grid grid-cols-[2fr_3fr] gap-4 px-4 py-2.5 odd:bg-alu">
                      <dt className="text-muted">{k}</dt>
                      <dd className="font-medium text-ink">{v}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}
          </div>
          <RelatedShelves productId={product.id} categories={categories} />
          <ProductReviews productId={product.id} onSummary={setRating} />
          <ProductQuestions productId={product.id} />
        </>
      )}
    </main>
  );
}
