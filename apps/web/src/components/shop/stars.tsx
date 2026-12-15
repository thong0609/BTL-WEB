"use client";

import { useEffect, useState } from "react";
import { useLocale, useMessages } from "@/i18n/client";
import { fetchSummaries, type RatingSummary } from "@/lib/reviews";

const STAR = "M12 2.8l2.75 5.57 6.15.9-4.45 4.33 1.05 6.12L12 16.83l-5.5 2.89 1.05-6.12L3.1 9.27l6.15-.9L12 2.8Z";

/** One star filled from the left by `fill` (0–1). */
export function StarIcon({ fill, className = "h-4 w-4" }: { fill: number; className?: string }) {
  const part = Math.max(0, Math.min(1, fill));
  return <span aria-hidden="true" className={`relative inline-block ${className}`}>
    <svg viewBox="0 0 24 24" className="absolute inset-0 h-full w-full text-key-edge" fill="currentColor"><path d={STAR} /></svg>
    <span className="absolute inset-0 overflow-hidden" style={{ width: `${part * 100}%` }}>
      <svg viewBox="0 0 24 24" className={`${className} max-w-none text-enter`} fill="currentColor"><path d={STAR} /></svg>
    </span>
  </span>;
}

/** Five stars filled to `value` (0–5), for the eye; the number is said in words. */
export function Stars({ value, className = "h-4 w-4" }: { value: number; className?: string }) {
  return <span aria-hidden="true" className="inline-flex">
    {[0, 1, 2, 3, 4].map((i) => <StarIcon key={i} fill={value - i} className={className} />)}
  </span>;
}

/** "★★★★½ 4,5 (12)" on a product card; nothing when there is no review yet. */
export function RatingBadge({ summary }: { summary: RatingSummary | undefined }) {
  const m = useMessages();
  const locale = useLocale();
  if (!summary || summary.count === 0 || summary.average === null) return null;
  const shown = Number(summary.average).toLocaleString(locale === "vi" ? "vi-VN" : "en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return <p className="mt-1 flex items-center gap-1 text-xs text-muted">
    <Stars value={Number(summary.average)} className="h-3.5 w-3.5" />
    <span aria-hidden="true" className="tabular-nums">{shown} ({summary.count})</span>
    <span className="sr-only">{`${m.reviews.stars(shown)}, ${m.reviews.count(summary.count)}`}</span>
  </p>;
}

/** Rating summaries for the products shown; cards simply show none if Order is unavailable. */
export function useRatings(productIds: string[]): Map<string, RatingSummary> {
  const key = [...productIds].sort().join(",");
  const [found, setFound] = useState<{ key: string; map: Map<string, RatingSummary> }>({ key: "", map: new Map() });
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    fetchSummaries(key.split(","), controller.signal)
      .then((map) => { if (!controller.signal.aborted) setFound({ key, map }); })
      .catch(() => { /* Stars are extra: the cards stay as they are. */ });
    return () => controller.abort();
  }, [key]);
  return found.key === key ? found.map : new Map();
}
