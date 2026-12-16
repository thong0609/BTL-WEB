"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { StatusBadge } from "@/components/order-list";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDateTime, formatMoney } from "@/i18n/format";
import { ApiError } from "@/lib/api-client";
import { trackOrder, trackProblem, type TrackedOrder } from "@/lib/track";

/** Finding an order by its number and the delivery phone, without signing in (DEC-32). */
export function OrderTrack() {
  const m = useMessages();
  const locale = useLocale();
  const t = m.track;
  const [number, setNumber] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [order, setOrder] = useState<TrackedOrder | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const wrong = trackProblem(number, phone);
    if (wrong) { setProblem(t.problems[wrong]); setOrder(null); return; }
    setBusy(true); setProblem(null);
    try { setOrder(await trackOrder(number, phone)); }
    catch (e) {
      setOrder(null);
      setProblem(e instanceof ApiError && e.code === "NOT_FOUND" ? t.problems.notFound
        : e instanceof ApiError && e.code === "RATE_LIMITED" ? t.problems.limited(Math.ceil(Number((e.details as { retryAfterSeconds?: number } | undefined)?.retryAfterSeconds ?? 900) / 60))
        : t.problems.generic);
    } finally { setBusy(false); }
  }

  return <div className="grid gap-8 lg:grid-cols-[5fr_7fr]">
    <section className="panel" aria-labelledby="track-form">
      <h2 id="track-form" className="text-lg font-semibold">{t.formTitle}</h2>
      <p className="mt-1 text-sm text-ink-soft">{t.formHint}</p>
      <form onSubmit={(e) => void submit(e)} noValidate className="mt-4 space-y-4">
        <label className="field-label">{t.number}
          <input className="field font-mono" autoComplete="off" spellCheck={false} value={number} disabled={busy} onChange={(e) => setNumber(e.target.value)} placeholder={t.numberPlaceholder} aria-describedby={problem ? "track-problem" : undefined} />
        </label>
        <label className="field-label">{t.phone}
          <input className="field" type="tel" inputMode="tel" autoComplete="tel" value={phone} disabled={busy} onChange={(e) => setPhone(e.target.value)} placeholder="09xx xxx xxx" />
        </label>
        <button className="btn-primary w-full" disabled={busy}>{busy ? t.searching : t.search}</button>
        {problem && <p id="track-problem" role="alert" className="text-sm text-bad">{problem}</p>}
      </form>
      <p className="mt-5 border-t border-rule pt-4 text-sm text-ink-soft">{t.signedIn} <Link href="/orders" className="text-link">{t.myOrders}</Link></p>
    </section>

    {order && <section className="panel" aria-labelledby="track-result" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="track-result" className="break-all font-mono text-lg font-semibold">{order.orderNumber}</h2>
        <StatusBadge status={order.status} />
      </div>
      <p className="mt-1 text-sm text-muted">{m.orderDetail.placedAt(formatDateTime(order.createdAt, locale))}{order.recipientName ? ` · ${t.for(order.recipientName)}` : ""}</p>
      <ol className="mt-5 space-y-4" aria-label={m.orderDetail.history}>
        {order.history.map((step, i) => <li key={`${step.createdAt}-${i}`} className="border-l-2 border-rule pl-4">
          <p className="font-medium">{m.orders.status[step.toStatus]}</p>
          <p className="text-xs text-muted">{formatDateTime(step.createdAt, locale)}</p>
        </li>)}
      </ol>
      <table className="mt-6 w-full text-left text-sm">
        <caption className="sr-only">{t.items}</caption>
        <tbody className="divide-y divide-rule border-y border-rule">
          {order.items.map((item, i) => <tr key={`${item.name}-${i}`}><td className="py-2 pr-3">{item.name} <span className="text-muted">× {item.quantity}</span></td><td className="py-2 text-right tabular-nums">{formatMoney(item.lineTotalAmount, locale)}</td></tr>)}
        </tbody>
      </table>
      <dl className="mt-3 space-y-1 text-sm">
        <div className="flex justify-between"><dt className="text-muted">{t.subtotal}</dt><dd className="tabular-nums">{formatMoney(order.subtotalAmount, locale)}</dd></div>
        {order.discountAmount !== "0" && <div className="flex justify-between"><dt className="text-muted">{t.discount}</dt><dd className="tabular-nums">−{formatMoney(order.discountAmount, locale)}</dd></div>}
        <div className="flex justify-between"><dt className="text-muted">{t.shipping}</dt><dd className="tabular-nums">{formatMoney(order.shippingFeeAmount, locale)}</dd></div>
        <div className="flex justify-between border-t border-rule pt-2 font-semibold"><dt>{t.total}</dt><dd className="tabular-nums">{formatMoney(order.totalAmount, locale)}</dd></div>
      </dl>
      <p className="mt-4 text-sm text-ink-soft">{m.orders.methods[order.paymentMethod]}{order.paymentStatus ? ` · ${m.orders.payment[order.paymentStatus]}` : ""}</p>
    </section>}
  </div>;
}
