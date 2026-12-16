"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DeskMat } from "@/components/shop/desk-mat";
import { ProductCard, ProductCardSkeleton } from "@/components/shop/product-card";
import { PromoBanner } from "@/components/shop/promo-banner";
import { useRatings } from "@/components/shop/stars";
import { useCategories } from "@/components/shop/use-categories";
import { useMessages } from "@/i18n/client";
import { fetchProducts, type Category, type Product } from "@/lib/catalog";
import { fetchBestSellerIds, fetchProductsInOrder, readRecent } from "@/lib/home";
import type { RatingSummary } from "@/lib/reviews";

const PER_SHELF = 4;

/** A shelf from another source than the catalog list; it shows nothing until it has products. */
function useShelf(load: (signal: AbortSignal) => Promise<Product[]>): Product[] {
  const [items, setItems] = useState<Product[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((found) => { if (!controller.signal.aborted) setItems(found); })
      .catch(() => { /* An extra shelf: the page works without it. */ });
    return () => controller.abort();
  }, [load]);
  return items;
}
const loadFeatured = (signal: AbortSignal) => fetchProducts({ featured: true, pageSize: 8, sort: "NEWEST" }, signal).then((page) => page.items);
const loadBestSellers = async (signal: AbortSignal) => fetchProductsInOrder(await fetchBestSellerIds(PER_SHELF, signal), signal);
const loadRecent = (signal: AbortSignal) => fetchProductsInOrder(readRecent().slice(0, PER_SHELF), signal);

function Shelf({ id, title, items, categories, ratings }: { id: string; title: string; items: Product[]; categories: Category[]; ratings: Map<string, RatingSummary> }) {
  if (!items.length) return null;
  return <section aria-labelledby={`shelf-${id}`} className="border-b border-rule py-12">
    <h2 id={`shelf-${id}`} className="text-2xl font-bold text-ink sm:text-[1.75rem]">{title}</h2>
    <div className="mt-6 grid grid-cols-2 gap-x-5 gap-y-8 md:grid-cols-4">
      {items.map((product) => <ProductCard key={product.id} product={product} categorySlug={categories.find((c) => c.id === product.categoryId)?.slug} rating={ratings.get(product.id)} />)}
    </div>
  </section>;
}

export default function HomePage() {
  const m = useMessages();
  const categories = useCategories();
  const [products, setProducts] = useState<Product[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchProducts({ pageSize: 48, sort: "NEWEST" }, controller.signal)
      .then((page) => { if (!controller.signal.aborted) setProducts(page.items); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, []);

  // One shelf per category, newest first, in the order the shop lists its categories.
  const shelves = categories
    .map((category) => ({ category, items: (products ?? []).filter((p) => p.categoryId === category.id) }))
    .filter((shelf) => shelf.items.length > 0);
  const featured = useShelf(loadFeatured);
  const bestSellers = useShelf(loadBestSellers);
  const recent = useShelf(loadRecent);
  const ratings = useRatings([...featured, ...bestSellers, ...recent, ...shelves.flatMap((shelf) => shelf.items.slice(0, PER_SHELF))].map((p) => p.id));

  return (
    <main>
      <section className="border-b border-rule">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-12 sm:px-6 md:grid-cols-[5fr_7fr] md:gap-12 md:py-16">
          <div>
            <h1 className="text-balance text-[2.75rem] font-bold leading-[1.02] text-ink [font-stretch:88%] sm:text-6xl">{m.home.title}</h1>
            <p className="mt-5 max-w-md text-lg leading-8 text-ink-soft">
              {m.home.lead}
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-4">
              <Link href="/products" className="btn-primary px-6">{m.home.browseAll}</Link>
              <Link href="/orders" className="text-link text-sm">{m.home.trackOrders}</Link>
            </div>
            <ul className="mt-10 grid max-w-md grid-cols-2 gap-6 border-t border-rule pt-6 text-sm">
              <li>
                <p className="font-semibold text-ink">{m.home.codTitle}</p>
                <p className="mt-1 leading-6 text-ink-soft">{m.home.codText}</p>
              </li>
              <li>
                <p className="font-semibold text-ink">{m.home.feeTitle}</p>
                <p className="mt-1 leading-6 text-ink-soft">{m.home.feeText}</p>
              </li>
            </ul>
          </div>
          <DeskMat products={products} categories={categories} />
        </div>
      </section>

      <PromoBanner />

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <Shelf id="featured" title={m.home.featured} items={featured} categories={categories} ratings={ratings} />
        <Shelf id="best" title={m.home.bestSellers} items={bestSellers} categories={categories} ratings={ratings} />
        <Shelf id="recent" title={m.home.recent} items={recent} categories={categories} ratings={ratings} />
        {failed ? (
          <p role="alert" className="mt-12 rounded-[10px] border border-rule bg-white p-8 text-center text-sm text-ink-soft">
            {m.home.loadFailed}
          </p>
        ) : products === null || categories.length === 0 ? (
          <section className="py-12" aria-busy="true">
            <div className="h-7 w-48 animate-pulse rounded bg-plate" />
            <div className="mt-6 grid grid-cols-2 gap-x-5 gap-y-8 md:grid-cols-4">
              {Array.from({ length: PER_SHELF }, (_, i) => <ProductCardSkeleton key={i} />)}
            </div>
          </section>
        ) : (
          shelves.map(({ category, items }) => (
            <section key={category.id} aria-labelledby={`shelf-${category.id}`} className="border-b border-rule py-12 last:border-b-0">
              <div className="flex items-baseline justify-between gap-4">
                <h2 id={`shelf-${category.id}`} className="text-2xl font-bold text-ink sm:text-[1.75rem]">{category.name}</h2>
                <Link href={`/products?category=${category.id}`} className="text-link whitespace-nowrap text-sm">
                  {m.home.seeAll}<span className="sr-only"> {category.name}</span>
                </Link>
              </div>
              <div className="mt-6 grid grid-cols-2 gap-x-5 gap-y-8 md:grid-cols-4">
                {items.slice(0, PER_SHELF).map((product) => (
                  <ProductCard key={product.id} product={product} categorySlug={category.slug} rating={ratings.get(product.id)} />
                ))}
              </div>
            </section>
          ))
        )}
      </div>
    </main>
  );
}
