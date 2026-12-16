"use client";

import { useEffect, useState } from "react";
import { ProductShelf } from "@/components/shop/product-shelf";
import { useRatings } from "@/components/shop/stars";
import { useMessages } from "@/i18n/client";
import type { Category, Product } from "@/lib/catalog";
import { fetchBoughtTogether, fetchRelated, withoutRepeats } from "@/lib/related";

type Found = { productId: string; items: Product[] };

function useFound(productId: string, load: (id: string, signal: AbortSignal) => Promise<Product[]>): Product[] {
  const [found, setFound] = useState<Found | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    load(productId, controller.signal)
      .then((items) => { if (!controller.signal.aborted) setFound({ productId, items }); })
      .catch(() => { /* An extra shelf: the page works without it. */ });
    return () => controller.abort();
  }, [productId, load]);
  return found?.productId === productId ? found.items : [];
}

/** "Bought together" then "Similar products" under a product; each hides when empty. */
export function RelatedShelves({ productId, categories }: { productId: string; categories: Category[] }) {
  const t = useMessages().product;
  const together = useFound(productId, fetchBoughtTogether);
  const related = withoutRepeats(together, useFound(productId, fetchRelated));
  const ratings = useRatings([...together, ...related].map((p) => p.id));
  return <>
    <ProductShelf id="together" title={t.boughtTogether} items={together} categories={categories} ratings={ratings} />
    <ProductShelf id="related" title={t.related} items={related} categories={categories} ratings={ratings} />
  </>;
}
