import { ProductCard } from "@/components/shop/product-card";
import type { Category, Product } from "@/lib/catalog";
import type { RatingSummary } from "@/lib/reviews";

/** A titled row of product cards; nothing at all when there are no products. */
export function ProductShelf({ id, title, items, categories, ratings }: { id: string; title: string; items: Product[]; categories: Category[]; ratings: Map<string, RatingSummary> }) {
  if (!items.length) return null;
  return <section aria-labelledby={`shelf-${id}`} className="border-b border-rule py-12">
    <h2 id={`shelf-${id}`} className="text-2xl font-bold text-ink sm:text-[1.75rem]">{title}</h2>
    <div className="mt-6 grid grid-cols-2 gap-x-5 gap-y-8 md:grid-cols-4">
      {items.map((product) => <ProductCard key={product.id} product={product} categorySlug={categories.find((c) => c.id === product.categoryId)?.slug} rating={ratings.get(product.id)} />)}
    </div>
  </section>;
}
