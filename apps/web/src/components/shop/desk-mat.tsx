"use client";

import { productPath } from "@/lib/seo";
import Link from "next/link";
import type { CSSProperties } from "react";
import { useLocale, useMessages } from "@/i18n/client";
import { formatVND, type Category, type Product } from "@/lib/catalog";
import { categoryKind, type CategoryKind } from "@/lib/site";
import { ProductVisual } from "./product-visual";

// Where things sit on a desk seen from above: the screen at the back, keyboard and mouse in
// front of it, headphones and a drive off to the side. Percentages of the mat's width/height.
const SLOTS: { x: number; y: number; w: number; r: number }[] = [
  { x: 6, y: 8, w: 34, r: -3 },
  { x: 50, y: 6, w: 32, r: 4 },
  { x: 41, y: 55, w: 20, r: 7 },
  { x: 67, y: 57, w: 23, r: -5 },
  { x: 9, y: 64, w: 19, r: 3 },
];
const ORDER: CategoryKind[] = ["monitor", "keyboard", "mouse", "headphones", "storage", "laptop"];

/** Up to five products for the mat: one per kind of desk item, those with a photo first. */
export function pickForMat(products: Product[], categories: Category[]): Product[] {
  const kindOf = (p: Product) => categoryKind(categories.find((c) => c.id === p.categoryId)?.slug);
  const pool = products.filter((p) => p.availability !== "OUT_OF_STOCK");
  const withPhoto = pool.filter((p) => p.images.length > 0);
  const chosen: Product[] = [];
  for (const kind of ORDER) {
    const hit = withPhoto.find((p) => kindOf(p) === kind) ?? pool.find((p) => kindOf(p) === kind);
    if (hit && !chosen.includes(hit)) chosen.push(hit);
  }
  for (const p of [...withPhoto, ...pool]) if (chosen.length < SLOTS.length && !chosen.includes(p)) chosen.push(p);
  return chosen.slice(0, SLOTS.length);
}

export function DeskMat({ products, categories }: { products: Product[] | null; categories: Category[] }) {
  const m = useMessages();
  const locale = useLocale();
  const items = products ? pickForMat(products, categories) : [];
  return (
    <section aria-label={m.home.deskMat} className="relative aspect-[10/7] w-full rounded-[22px] bg-mat p-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,.06)]">
      {/* The stitched edge every cloth desk mat has. */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-2.5 rounded-[15px] border border-dashed border-white/20" />
      {items.map((product, index) => {
        const slot = SLOTS[index];
        const category = categories.find((c) => c.id === product.categoryId);
        const style = {
          left: `${slot.x}%`,
          top: `${slot.y}%`,
          width: `${slot.w}%`,
          "--r": `${slot.r}deg`,
          animationDelay: `${120 + index * 110}ms`,
        } as CSSProperties;
        return (
          <Link
            key={product.id}
            href={productPath(product)}
            aria-label={`${product.name}, ${formatVND(product.priceAmount, locale)}`}
            className="mat-item group absolute block rounded-lg"
            style={style}
          >
            <span className="block transition-transform duration-200 group-hover:-translate-y-1.5 group-focus-visible:-translate-y-1.5 motion-reduce:transition-none">
              <span className="block aspect-square overflow-hidden rounded-lg bg-plate shadow-[0_14px_24px_-10px_rgba(0,0,0,.65)] transition-shadow duration-200 group-hover:shadow-[0_22px_32px_-12px_rgba(0,0,0,.7)]">
                <ProductVisual image={product.images[0]} name={product.name} category={category?.slug} size={320} priority={index < 2} />
              </span>
              <span className="absolute -bottom-2.5 left-2 rotate-[-3deg] rounded-[3px] bg-enter px-1.5 py-0.5 text-[0.6875rem] font-bold tabular-nums leading-none text-ink shadow-sm sm:text-xs">
                {formatVND(product.priceAmount, locale)}
              </span>
            </span>
          </Link>
        );
      })}
    </section>
  );
}
