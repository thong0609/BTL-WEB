import Link from "next/link";
import { ProductCard } from "@/components/shop/product-card";
import type { Category, Product } from "@/lib/catalog";
import type { RatingSummary } from "@/lib/reviews";

/** A titled white block of product cards, with a "see all" link when there is a fuller list; nothing when empty. */
export function ProductShelf({ id, title, items, categories, ratings, more }: {
  id: string;
  title: string;
  items: Product[];
  categories: Category[];
  ratings: Map<string, RatingSummary>;
  more?: { href: string; label: string };
}) {
  if (!items.length) return null;
  return <section aria-labelledby={`shelf-${id}`} className="store-block mt-5 p-4 sm:p-5">
    <div className="flex items-center justify-between gap-4 border-b border-rule pb-3">
      <h2 id={`shelf-${id}`} className="relative pl-3 text-xl font-bold text-ink before:absolute before:inset-y-1 before:left-0 before:w-1 before:rounded-full before:bg-cobalt sm:text-[1.375rem]">{title}</h2>
      {more && <Link href={more.href} className="whitespace-nowrap text-sm font-semibold text-cobalt hover:underline">
        {more.label}<span className="sr-only"> {title}</span><span aria-hidden="true"> ›</span>
      </Link>}
    </div>
    <div className="-mx-4 mt-4 grid auto-cols-[46%] grid-flow-col gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:auto-cols-auto sm:grid-flow-row sm:grid-cols-3 sm:overflow-visible sm:px-0 sm:pb-0 lg:grid-cols-5">
      {items.map((product) => <ProductCard key={product.id} product={product} categorySlug={categories.find((c) => c.id === product.categoryId)?.slug} rating={ratings.get(product.id)} />)}
    </div>
  </section>;
}
