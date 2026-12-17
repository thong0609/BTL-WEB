"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ProductCardSkeleton } from "@/components/shop/product-card";
import { ProductShelf } from "@/components/shop/product-shelf";
import { CategoryIcon } from "@/components/shop/product-visual";
import { PromoBanner } from "@/components/shop/promo-banner";
import { useRatings } from "@/components/shop/stars";
import { useCategories } from "@/components/shop/use-categories";
import { useMessages } from "@/i18n/client";
import { fetchProducts, type Category, type Product } from "@/lib/catalog";
import { fetchBestSellerIds, fetchProductsInOrder, readRecent } from "@/lib/home";

const PER_SHELF = 5;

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
const loadFeatured = (signal: AbortSignal) => fetchProducts({ featured: true, pageSize: PER_SHELF * 2, sort: "NEWEST" }, signal).then((page) => page.items);
const loadBestSellers = async (signal: AbortSignal) => fetchProductsInOrder(await fetchBestSellerIds(PER_SHELF, signal), signal);
const loadRecent = (signal: AbortSignal) => fetchProductsInOrder(readRecent().slice(0, PER_SHELF), signal);

const icon = { viewBox: "0 0 24 24", "aria-hidden": true, fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", className: "h-6 w-6" } as const;
const PROMISE_ICONS = {
  cod: <svg {...icon}><rect x="3" y="6" width="18" height="12" rx="2" /><circle cx="12" cy="12" r="2.5" /><path d="M6.5 9.5v5M17.5 9.5v5" /></svg>,
  fee: <svg {...icon}><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7" /><circle cx="7" cy="17.5" r="1.8" /><circle cx="17" cy="17.5" r="1.8" /></svg>,
  genuine: <svg {...icon}><path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z" /><path d="m9 12 2 2 4-4" /></svg>,
  support: <svg {...icon}><path d="M5 17a8 8 0 1 1 3 2.5L4 20z" /><path d="M9 10.5h6M9 13.5h4" /></svg>,
};

/** The category list beside the banner, on wide screens; the header's menu does this job elsewhere. */
function CategorySidebar({ categories, allLabel, label }: { categories: Category[]; allLabel: string; label: string }) {
  return <nav aria-label={label} className="store-block hidden flex-col py-2 lg:flex">
    <ul className="flex-1">
      {categories.slice(0, 9).map((category) => <li key={category.id}>
        <Link href={`/products?category=${category.id}`} className="group flex items-center gap-3 px-4 py-2 text-sm font-medium text-ink-soft hover:bg-cobalt-wash hover:text-cobalt">
          <CategoryIcon category={category.slug} className="h-8 w-8 shrink-0 group-hover:bg-white" iconClassName="h-5 w-5" />
          <span className="flex-1 truncate">{category.name}</span>
          <span aria-hidden="true" className="text-key-edge group-hover:text-cobalt">›</span>
        </Link>
      </li>)}
    </ul>
    <Link href="/products" className="mx-4 mt-1 border-t border-rule pt-3 pb-1 text-sm font-semibold text-cobalt hover:underline">{allLabel}</Link>
  </nav>;
}

function SideTile({ href, title, text, tone }: { href: string; title: string; text: string; tone: string }) {
  return <Link href={href} className={`group flex flex-1 flex-col justify-end rounded-xl p-5 ${tone}`}>
    <span className="text-lg font-bold leading-tight">{title}</span>
    <span className="mt-1 text-sm leading-5 opacity-85">{text}</span>
    <span aria-hidden="true" className="mt-3 text-sm font-semibold transition-transform group-hover:translate-x-1 motion-reduce:transition-none">→</span>
  </Link>;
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

  const promises = [
    { key: "cod", title: m.home.codTitle, text: m.home.codText },
    { key: "fee", title: m.home.feeTitle, text: m.home.feeText },
    { key: "genuine", title: m.home.genuineTitle, text: m.home.genuineText },
    { key: "support", title: m.home.supportTitle, text: m.home.supportText },
  ] as const;

  return (
    <main className="mx-auto max-w-6xl px-4 pb-4 pt-5 sm:px-6">
      <h1 className="sr-only">{m.home.title}</h1>
      <div className="grid gap-4 lg:grid-cols-[15rem_minmax(0,1fr)_15rem]">
        <CategorySidebar categories={categories} allLabel={m.home.browseAll} label={m.nav.categories} />
        <PromoBanner className="lg:min-h-80" />
        <div className="hidden flex-col gap-4 lg:flex">
          <SideTile href="/track" title={m.home.trackOrders} text={m.home.trackText} tone="bg-night text-white" />
          <SideTile href="/policies/returns" title={m.home.returnsTile} text={m.home.returnsTileText} tone="bg-cobalt-wash text-night" />
        </div>
      </div>

      <section aria-label={m.home.promises} className="store-block mt-4 grid gap-4 p-4 sm:grid-cols-2 sm:p-5 lg:grid-cols-4">
        {promises.map((item) => <div key={item.key} className="flex items-start gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-cobalt-wash text-cobalt">{PROMISE_ICONS[item.key]}</span>
          <div>
            <p className="text-sm font-semibold text-ink">{item.title}</p>
            <p className="mt-0.5 text-xs leading-5 text-ink-soft">{item.text}</p>
          </div>
        </div>)}
      </section>

      <ProductShelf id="featured" title={m.home.featured} items={featured} categories={categories} ratings={ratings} />
      <ProductShelf id="best" title={m.home.bestSellers} items={bestSellers} categories={categories} ratings={ratings} />
      <ProductShelf id="recent" title={m.home.recent} items={recent} categories={categories} ratings={ratings} />
      {failed ? (
        <p role="alert" className="store-block mt-5 p-8 text-center text-sm text-ink-soft">
          {m.home.loadFailed}
        </p>
      ) : products === null || categories.length === 0 ? (
        <section className="store-block mt-5 p-5" aria-busy="true">
          <div className="h-7 w-48 animate-pulse rounded bg-plate" />
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {Array.from({ length: PER_SHELF }, (_, i) => <ProductCardSkeleton key={i} />)}
          </div>
        </section>
      ) : (
        shelves.map(({ category, items }) => (
          <ProductShelf key={category.id} id={category.id} title={category.name} items={items.slice(0, PER_SHELF)} categories={categories} ratings={ratings}
            more={{ href: `/products?category=${category.id}`, label: m.home.seeAll }} />
        ))
      )}
    </main>
  );
}
