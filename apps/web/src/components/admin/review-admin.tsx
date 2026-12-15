"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { SessionGate, type Session } from "@/components/order-session";
import { StarIcon } from "@/components/shop/stars";
import { useLocale, useMessages } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";
import { formatDateTime } from "@/i18n/format";
import { fetchAdminReviews, moderateReview, type AdminReview, type AdminReviewPage } from "@/lib/reviews";

export function ReviewAdmin() {
  return <SessionGate admin>{(session) => <Reviews session={session} />}</SessionGate>;
}

type Filter = "all" | "visible" | "hidden";
const HIDDEN: Record<Filter, boolean | null> = { all: null, visible: false, hidden: true };

function Reviews({ session }: { session: Session }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.admin.reviews;
  const [filter, setFilter] = useState<Filter>("all");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AdminReviewPage | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchAdminReviews(session.request, { page, hidden: HIDDEN[filter] }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) { setData(result); setLoadError(null); } })
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoadError(e); });
    return () => controller.abort();
  }, [session.request, page, filter, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  async function toggle(review: AdminReview) {
    setBusy(true); setProblem(null); setDone(null);
    try {
      const saved = await moderateReview(session.request, review.id, !review.isHidden);
      setDone(saved.isHidden ? t.hiddenDone : t.shownDone);
      reload();
    } catch (e) { setProblem(adminErrorText(e, t.updateFailed, m)); }
    finally { setBusy(false); }
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;
  return <section className="panel overflow-x-auto" aria-labelledby="review-list">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <h2 id="review-list" className="text-xl font-bold">{t.title}</h2>
      <div className="flex items-end gap-3">
        <label className="field-label">{t.filter}
          <select className="field mt-1" value={filter} onChange={(e) => { setFilter(e.target.value as Filter); setPage(1); }}>
            {(Object.keys(HIDDEN) as Filter[]).map((f) => <option key={f} value={f}>{t.filters[f]}</option>)}
          </select>
        </label>
        <button type="button" className="btn-secondary" onClick={reload}>{m.admin.common.reload}</button>
      </div>
    </div>
    {problem && <p role="alert" className="alert-error mt-4">{problem}</p>}
    {done && <p role="status" className="alert-info mt-4">{done}</p>}
    {loadError !== null ? <p role="alert" className="alert-error mt-4">{adminErrorText(loadError, t.loadFailed, m)}</p>
      : data === null ? <p role="status" className="mt-4 text-sm text-ink-soft">{t.loading}</p>
      : data.items.length === 0 ? <p className="mt-4 text-sm text-ink-soft">{t.empty}</p>
      : <table className="mt-4 w-full min-w-[44rem] text-left text-sm">
        <caption className="sr-only">{t.title}</caption>
        <thead className="border-b border-rule text-xs uppercase tracking-wide text-muted">
          <tr><th className="py-2 pr-3">{t.product}</th><th className="py-2 pr-3">{t.review}</th><th className="py-2 pr-3">{t.author}</th><th className="py-2 pr-3">{t.date}</th><th className="py-2 pr-3">{t.state}</th><th className="py-2"><span className="sr-only">{t.hide}</span></th></tr>
        </thead>
        <tbody className="divide-y divide-rule">{data.items.map((review) => <tr key={review.id} className="align-top" data-review-id={review.id}>
          <td className="py-3 pr-3"><Link href={`/products/${review.productId}`} className="text-link">{review.productName}</Link></td>
          <td className="max-w-md py-3 pr-3">
            <span className="inline-flex items-center gap-1 font-semibold tabular-nums"><StarIcon fill={1} className="h-4 w-4" />{review.rating}<span className="sr-only">{m.reviews.stars(String(review.rating))}</span></span>
            <span className="mt-1 block whitespace-pre-line break-words text-ink-soft">{review.comment ?? t.noComment}</span>
          </td>
          <td className="py-3 pr-3">{review.authorName ?? m.reviews.customer}</td>
          <td className="py-3 pr-3 whitespace-nowrap">{formatDateTime(review.createdAt, locale)}</td>
          <td className="py-3 pr-3"><span className={`inline-block whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-semibold ${review.isHidden ? "border-rule bg-plate text-ink-soft" : "border-ok/40 bg-ok/10 text-ok"}`}>{review.isHidden ? t.hiddenState : t.shown}</span></td>
          <td className="py-3 text-right"><button type="button" className="text-link whitespace-nowrap" disabled={busy} onClick={() => void toggle(review)}>{review.isHidden ? t.show : t.hide}</button></td>
        </tr>)}</tbody>
      </table>}
    {data && data.total > data.pageSize && <div className="mt-4 flex items-center justify-between gap-3 text-sm">
      <button type="button" className="btn-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t.previous}</button>
      <span className="text-muted">{t.page(page, pages, data.total)}</span>
      <button type="button" className="btn-secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t.next}</button>
    </div>}
  </section>;
}
