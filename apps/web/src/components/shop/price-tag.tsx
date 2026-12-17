"use client";

import { useLocale, useMessages } from "@/i18n/client";
import { discountPercent, formatVND } from "@/lib/catalog";

type Size = "sm" | "md" | "card" | "lg";

const PRICE: Record<Size, string> = {
  sm: "text-sm font-semibold",
  md: "text-base font-semibold",
  card: "text-base font-bold",
  lg: "font-display text-4xl font-bold",
};
const WAS: Record<Size, string> = { sm: "text-xs", md: "text-sm", card: "text-xs", lg: "text-lg" };

/**
 * The price, and while a reduction is shown the crossed-out earlier price with the percent saved.
 * The earlier price comes from Catalog's price history (the lowest of the 30 days before the cut).
 */
export function PriceTag({
  price,
  compareAt,
  size = "md",
  className = "",
}: {
  price: string;
  compareAt?: string | null;
  size?: Size;
  className?: string;
}) {
  const locale = useLocale();
  const m = useMessages();
  const percent = discountPercent(price, compareAt);
  return (
    <span className={`inline-flex flex-wrap items-baseline gap-x-2 gap-y-0.5 tabular-nums ${className}`}>
      <span className={`${PRICE[size]} ${percent !== null || size === "card" || size === "lg" ? "text-bad" : "text-ink"}`}>
        {percent !== null ? <span className="sr-only">{m.price.now} </span> : null}
        {formatVND(price, locale)}
      </span>
      {percent !== null && compareAt ? (
        <>
          <s className={`${WAS[size]} text-muted`}>
            <span className="sr-only">{m.price.was} </span>
            {formatVND(compareAt, locale)}
          </s>
          <span className="rounded bg-bad px-1 py-px text-xs font-bold leading-tight text-white">
            <span aria-hidden="true">-{percent}%</span>
            <span className="sr-only">{m.price.saved(percent)}</span>
          </span>
        </>
      ) : null}
    </span>
  );
}
