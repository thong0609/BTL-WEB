"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDate } from "@/i18n/format";
import type { Messages } from "@/i18n/messages";
import { ApiError } from "@/lib/api-client";
import { isSignedIn, loginUrl } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import { COMMENT_MAX, deleteReview, fetchMyReview, fetchReviews, reviewInput, reviewProblem, share, writeReview, type MyReview, type RatingSummary, type Review } from "@/lib/reviews";
import { StarIcon, Stars } from "./shop/stars";

const PAGE = 10;
type Say = (m: Messages) => string;

function averageText(summary: RatingSummary, locale: string) {
  return Number(summary.average).toLocaleString(locale === "vi" ? "vi-VN" : "en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

/** Reviews of one product (DEC-25): the summary, the reviews, and the signed-in customer's own. */
export function ProductReviews({ productId, onSummary }: { productId: string; onSummary?: (summary: RatingSummary) => void }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.reviews;
  const [summary, setSummary] = useState<RatingSummary | null>(null);
  const [items, setItems] = useState<Review[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchReviews(productId, 1, PAGE, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setSummary(result.summary); setItems(result.items); setTotal(result.total); setPage(1); setFailed(false);
        onSummary?.(result.summary);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [productId, tick, onSummary]);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  async function more() {
    setBusy(true);
    try {
      const next = await fetchReviews(productId, page + 1, PAGE);
      // A review written meanwhile shifts the pages: keep each review once.
      setItems((shown) => [...shown, ...next.items.filter((r) => !shown.some((s) => s.id === r.id))]);
      setPage(page + 1); setTotal(next.total);
    } catch { setFailed(true); }
    finally { setBusy(false); }
  }

  return <section id="reviews" aria-labelledby="reviews-title" className="mt-16 border-t border-rule pt-10">
    <h2 id="reviews-title" className="text-2xl font-bold text-ink">{t.title}</h2>
    {failed && <p role="alert" className="mt-4 text-sm text-bad">{t.loadFailed} <button type="button" className="text-link" onClick={() => { setFailed(false); reload(); }}>{t.retry}</button></p>}
    {!summary && !failed && <p role="status" className="mt-4 text-sm text-ink-soft">{t.loading}</p>}
    {summary && <div className="mt-6 grid gap-10 lg:grid-cols-[5fr_7fr] lg:gap-14">
      <div>
        {summary.count > 0 && summary.average !== null ? <div className="flex items-center gap-4">
          <p className="font-display text-5xl font-bold tabular-nums text-ink">{averageText(summary, locale)}</p>
          <div>
            <Stars value={Number(summary.average)} className="h-5 w-5" />
            <p className="mt-1 text-sm text-muted">{t.count(summary.count)}</p>
          </div>
          <span className="sr-only">{t.stars(averageText(summary, locale))}</span>
        </div> : <p className="text-sm text-ink-soft">{t.none}</p>}
        {summary.count > 0 && <ul className="mt-5 space-y-1.5 text-sm" aria-label={t.title}>
          {[5, 4, 3, 2, 1].map((n) => <li key={n} className="flex items-center gap-3">
            <span className="w-12 shrink-0 text-muted">{t.starLabel(n)}</span>
            <span className="h-2 flex-1 overflow-hidden rounded-full bg-plate"><span className="block h-full rounded-full bg-enter" style={{ width: `${share(summary, n)}%` }} /></span>
            <span className="w-8 shrink-0 text-right tabular-nums text-muted">{summary.distribution[n - 1]}</span>
          </li>)}
        </ul>}
        <MyReviewBox productId={productId} onChanged={reload} />
      </div>
      <div>
        {items.length > 0 && <ul className="divide-y divide-rule border-y border-rule">{items.map((r) => <ReviewItem key={r.id} review={r} />)}</ul>}
        {items.length < total && <button type="button" className="btn-secondary mt-4" disabled={busy} onClick={() => void more()}>{t.more}</button>}
      </div>
    </div>}
  </section>;
}

function ReviewItem({ review }: { review: Review }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.reviews;
  const edited = review.updatedAt.slice(0, 16) !== review.createdAt.slice(0, 16);
  return <li className="py-4">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <Stars value={review.rating} className="h-4 w-4" />
      <span className="sr-only">{t.stars(String(review.rating))}</span>
      <span className="text-sm font-medium text-ink">{review.authorName ?? t.customer}</span>
      <span className="text-xs text-muted">{formatDate(review.createdAt, locale)}{edited ? ` · ${t.edited}` : ""}</span>
    </div>
    {review.comment && <p className="mt-2 whitespace-pre-line break-words text-sm leading-6 text-ink-soft">{review.comment}</p>}
  </li>;
}

/** The signed-in customer's review: a form once they received the product. */
function MyReviewBox({ productId, onChanged }: { productId: string; onChanged: () => void }) {
  const m = useMessages();
  const t = m.reviews;
  const auth = useAuth();
  const pathname = usePathname();
  const signedIn = isSignedIn(auth.state);
  const role = auth.state.user?.role;
  const { authorizedRequest } = auth;
  const [mine, setMine] = useState<MyReview | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<Say | null>(null);
  const [problem, setProblem] = useState<Say | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!signedIn || role !== "CUSTOMER") return;
    const controller = new AbortController();
    fetchMyReview(authorizedRequest, productId, controller.signal)
      .then((found) => { if (!controller.signal.aborted) setMine(found); })
      .catch(() => { /* The public reviews still show. */ });
    return () => controller.abort();
  }, [signedIn, role, authorizedRequest, productId]);

  if (auth.state.status === "anonymous") return <p className="mt-6 text-sm text-ink-soft">{t.signIn} <Link href={loginUrl(pathname)} className="text-link">{t.signInLink}</Link></p>;
  if (!signedIn) return null;
  if (role === "ADMIN") return <p className="mt-6 text-sm text-muted">{t.adminNote}</p>;
  if (!mine) return null;

  async function save(rating: number, comment: string) {
    const input = reviewInput(rating, comment);
    const wrong = reviewProblem(input);
    if (wrong) { setProblem(() => (x: Messages) => x.reviews.problems[wrong]); return; }
    setBusy(true); setProblem(null); setNotice(null);
    try {
      setMine(await writeReview(authorizedRequest, productId, input));
      setEditing(false); setNotice(() => (x: Messages) => x.reviews.saved); onChanged();
    } catch (e) { setProblem(() => failure(e)); }
    finally { setBusy(false); }
  }
  async function remove() {
    setBusy(true); setProblem(null); setNotice(null);
    try {
      await deleteReview(authorizedRequest, productId);
      setMine({ canReview: mine?.canReview ?? false, review: null, hidden: false });
      setConfirming(false); setNotice(() => (x: Messages) => x.reviews.removed); onChanged();
    } catch (e) { setProblem(() => failure(e)); }
    finally { setBusy(false); }
  }

  const status = <>
    {notice && <p role="status" className="mt-3 text-sm text-ok">{notice(m)}</p>}
    {problem && <p id="review-problem" role="alert" className="mt-3 text-sm text-bad">{problem(m)}</p>}
  </>;
  if (!mine.review && !mine.canReview) return <div className="mt-6"><p className="text-sm text-muted">{t.notYet}</p>{status}</div>;
  if (!mine.review || editing) {
    return <div className="mt-6 rounded-[10px] bg-white p-5 ring-1 ring-rule">
      <h3 className="font-semibold text-ink">{mine.review ? t.edit : t.write}</h3>
      <ReviewForm key={mine.review?.updatedAt ?? "new"} initial={mine.review} busy={busy} onSave={save} onCancel={mine.review ? () => setEditing(false) : undefined} />
      {status}
    </div>;
  }
  return <div className="mt-6 rounded-[10px] bg-white p-5 ring-1 ring-rule">
    <h3 className="font-semibold text-ink">{t.yours}</h3>
    {mine.hidden && <p className="mt-2 text-sm text-bad">{t.hidden}</p>}
    <ul><ReviewItem review={mine.review} /></ul>
    {confirming
      ? <div className="flex flex-wrap items-center gap-3 text-sm"><span>{t.confirmRemove}</span><button type="button" className="text-link text-bad" disabled={busy} onClick={() => void remove()}>{t.yes}</button><button type="button" className="text-link" disabled={busy} onClick={() => setConfirming(false)}>{t.cancel}</button></div>
      : <div className="flex flex-wrap gap-4 text-sm"><button type="button" className="text-link" onClick={() => { setEditing(true); setNotice(null); }}>{t.edit}</button><button type="button" className="text-link" onClick={() => setConfirming(true)}>{t.remove}</button></div>}
    {status}
  </div>;
}

function failure(error: unknown): Say {
  return (m) => {
    const known = m.reviews.errors;
    return error instanceof ApiError && (error.code === "REVIEW_NOT_ALLOWED" || error.code === "NOT_FOUND") ? known[error.code] : known.generic;
  };
}

function ReviewForm({ initial, busy, onSave, onCancel }: { initial: Review | null; busy: boolean; onSave: (rating: number, comment: string) => void; onCancel?: () => void }) {
  const m = useMessages();
  const t = m.reviews;
  const [rating, setRating] = useState(initial?.rating ?? 0);
  const [comment, setComment] = useState(initial?.comment ?? "");
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); onSave(rating, comment); }
  return <form onSubmit={submit} noValidate className="mt-3 space-y-3">
    <fieldset disabled={busy}>
      <legend className="field-label">{t.rating}</legend>
      <div className="mt-1 flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => <label key={n} className="cursor-pointer">
          <input type="radio" name="rating" value={n} checked={rating === n} onChange={() => setRating(n)} className="peer sr-only" aria-label={t.pick(n)} />
          <span className="block rounded peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-cobalt"><StarIcon fill={rating >= n ? 1 : 0} className="h-7 w-7" /></span>
        </label>)}
      </div>
    </fieldset>
    <label className="field-label">{t.comment}
      <textarea name="comment" className="field" rows={4} maxLength={COMMENT_MAX} placeholder={t.commentPlaceholder} value={comment} disabled={busy} onChange={(e) => setComment(e.target.value)} />
    </label>
    <p className="text-xs text-muted">{t.commentLeft(COMMENT_MAX - comment.length)}</p>
    <div className="flex gap-3">
      <button className="btn-primary" disabled={busy}>{busy ? t.saving : t.save}</button>
      {onCancel && <button type="button" className="btn-secondary" disabled={busy} onClick={onCancel}>{t.cancel}</button>}
    </div>
  </form>;
}
