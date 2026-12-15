"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { SessionGate, type Session } from "@/components/order-session";
import { useLocale, useMessages } from "@/i18n/client";
import type { Locale } from "@/i18n/config";
import { adminErrorText } from "@/i18n/errors";
import { formatMoney } from "@/i18n/format";
import { PRESETS, axisTicks, fetchRevenue, presetRange, rangeProblem, vietnamToday, type Group, type Preset, type Range, type RevenuePoint, type RevenueReport } from "@/lib/reports";

export function RevenueReportView() {
  return <SessionGate admin>{(session) => <Report session={session} />}</SessionGate>;
}

const INTL: Record<Locale, string> = { vi: "vi-VN", en: "en-US" };

/** "01/12" for a day, "12/2026" for a month: periods are calendar dates, shown as such (UTC). */
function periodText(period: string, locale: Locale, long = false): string {
  const day = period.length === 10;
  const date = new Date(`${day ? period : `${period}-01`}T00:00:00Z`);
  const options: Intl.DateTimeFormatOptions = day
    ? { day: "2-digit", month: "2-digit", ...(long ? { year: "numeric" } : {}), timeZone: "UTC" }
    : { month: "2-digit", year: "numeric", timeZone: "UTC" };
  return new Intl.DateTimeFormat(INTL[locale], options).format(date);
}
const compact = (n: number, locale: Locale) => new Intl.NumberFormat(INTL[locale], { notation: "compact", maximumFractionDigits: 1 }).format(n);

function Report({ session }: { session: Session }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.admin.reports;
  const [preset, setPreset] = useState<Preset | null>("30d");
  const [range, setRange] = useState<Range>(() => presetRange("30d", vietnamToday()));
  const [draft, setDraft] = useState<Range>(range);
  const [problem, setProblem] = useState<string | null>(null);
  // The last answer and the range it was for: loading while that is not the range shown.
  const [answer, setAnswer] = useState<{ range: Range; data: RevenueReport | null; error: unknown } | null>(null);
  const data = answer?.data ?? null;
  const loadError = answer?.range === range ? answer.error : null;
  const loading = answer?.range !== range;

  useEffect(() => {
    const controller = new AbortController();
    fetchRevenue(session.request, range, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setAnswer({ range, data: result, error: null }); })
      .catch((e: unknown) => { if (!controller.signal.aborted) setAnswer((last) => ({ range, data: last?.data ?? null, error: e })); });
    return () => controller.abort();
  }, [session.request, range]);

  function choose(p: Preset) {
    const next = presetRange(p, vietnamToday());
    setPreset(p); setRange(next); setDraft(next); setProblem(null);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const wrong = rangeProblem(draft);
    if (wrong) { setProblem(t.problems[wrong]); return; }
    setProblem(null); setPreset(null); setRange({ ...draft });
  }

  const totals = data?.totals;
  return <div className="space-y-6">
    {/* One row of filters, above everything it scopes. */}
    <section className="panel" aria-labelledby="report-range">
      <h2 id="report-range" className="sr-only">{t.range}</h2>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <div role="group" aria-label={t.presetsLabel} className="flex flex-wrap gap-2">
          {PRESETS.map((p) => <button key={p} type="button" aria-pressed={preset === p} onClick={() => choose(p)}
            className={`rounded-full border px-3 py-1.5 text-sm font-semibold ${preset === p ? "border-ink bg-ink text-white" : "border-rule bg-white text-ink hover:border-ink"}`}>{t.presets[p]}</button>)}
        </div>
        <form onSubmit={submit} noValidate className="flex flex-wrap items-end gap-3">
          <label className="field-label">{t.from}<input type="date" className="field mt-1" value={draft.from} min="2000-01-01" max="2100-12-31" onChange={(e) => setDraft({ ...draft, from: e.target.value })} /></label>
          <label className="field-label">{t.to}<input type="date" className="field mt-1" value={draft.to} min="2000-01-01" max="2100-12-31" onChange={(e) => setDraft({ ...draft, to: e.target.value })} /></label>
          <label className="field-label">{t.groupBy}
            <select className="field mt-1" value={draft.groupBy} onChange={(e) => setDraft({ ...draft, groupBy: e.target.value as Group })}>
              <option value="DAY">{t.groups.DAY}</option>
              <option value="MONTH">{t.groups.MONTH}</option>
            </select>
          </label>
          <button className="btn-secondary">{t.apply}</button>
        </form>
      </div>
      {problem && <p role="alert" className="alert-error mt-4">{problem}</p>}
      <p className="mt-3 text-xs text-muted">{t.basis}</p>
    </section>

    {loadError !== null && <p role="alert" className="alert-error">{adminErrorText(loadError, t.loadFailed, m)}</p>}
    {!data && loading && <p role="status" className="text-sm text-ink-soft">{t.loading}</p>}
    {/* A reload keeps the previous figures, dimmed, instead of a flash. */}
    {data && totals && <div className={`space-y-6 transition-opacity ${loading ? "opacity-50" : ""}`} aria-busy={loading}>
      <section aria-labelledby="report-totals" className="grid gap-4 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <h2 id="report-totals" className="sr-only">{t.totals}</h2>
        <div className="panel">
          <p className="text-sm text-muted">{t.revenue}</p>
          <p className="mt-1 text-5xl font-bold text-ink">{formatMoney(totals.revenueAmount, locale)}</p>
          <p className="mt-2 text-xs text-muted">{t.breakdown(formatMoney(totals.subtotalAmount, locale), formatMoney(totals.discountAmount, locale), formatMoney(totals.shippingFeeAmount, locale))}</p>
        </div>
        {[[t.orders, totals.orderCount.toLocaleString(INTL[locale])], [t.average, formatMoney(totals.averageOrderAmount, locale)], [t.itemsSold, totals.itemsSold.toLocaleString(INTL[locale])]].map(([label, value]) =>
          <div key={label} className="panel"><p className="text-sm text-muted">{label}</p><p className="mt-1 text-2xl font-semibold text-ink">{value}</p></div>)}
      </section>

      <section className="panel" aria-labelledby="report-chart">
        <h2 id="report-chart" className="text-xl font-bold">{t.chartTitle[data.groupBy]}</h2>
        <p className="mt-1 text-sm text-muted">{t.period(periodText(data.from, locale, true), periodText(data.to, locale, true))}</p>
        {totals.orderCount === 0 ? <p className="mt-6 text-sm text-ink-soft">{t.empty}</p> : <Columns series={data.series} locale={locale} />}
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-link">{t.tableView}</summary>
          <table className="mt-3 w-full max-w-xl text-left">
            <caption className="sr-only">{t.chartTitle[data.groupBy]}</caption>
            <thead className="border-b border-rule text-xs uppercase tracking-wide text-muted"><tr><th className="py-2 pr-3">{t.groups[data.groupBy]}</th><th className="py-2 pr-3 text-right">{t.orders}</th><th className="py-2 text-right">{t.revenue}</th></tr></thead>
            <tbody className="divide-y divide-rule tabular-nums">{data.series.map((p) => <tr key={p.period}><td className="py-1.5 pr-3">{periodText(p.period, locale, true)}</td><td className="py-1.5 pr-3 text-right">{p.orderCount}</td><td className="py-1.5 text-right">{formatMoney(p.revenueAmount, locale)}</td></tr>)}</tbody>
          </table>
        </details>
      </section>

      <section className="panel overflow-x-auto" aria-labelledby="report-top">
        <h2 id="report-top" className="text-xl font-bold">{t.topTitle}</h2>
        <p className="mt-1 text-sm text-muted">{t.topLead}</p>
        {data.topProducts.length === 0 ? <p className="mt-4 text-sm text-ink-soft">{t.empty}</p> : <table className="mt-4 w-full min-w-[36rem] text-left text-sm">
          <caption className="sr-only">{t.topTitle}</caption>
          <thead className="border-b border-rule text-xs uppercase tracking-wide text-muted"><tr><th className="py-2 pr-3">#</th><th className="py-2 pr-3">{t.product}</th><th className="py-2 pr-3">{t.sku}</th><th className="py-2 pr-3 text-right">{t.quantity}</th><th className="py-2 text-right">{t.goods}</th></tr></thead>
          <tbody className="divide-y divide-rule">{data.topProducts.map((p, i) => <tr key={p.productId}>
            <td className="py-2.5 pr-3 tabular-nums text-muted">{i + 1}</td>
            <td className="py-2.5 pr-3"><Link href={`/products/${p.productId}`} className="text-link">{p.productName}</Link></td>
            <td className="py-2.5 pr-3 text-ink-soft">{p.productSku}</td>
            <td className="py-2.5 pr-3 text-right tabular-nums">{p.quantity.toLocaleString(INTL[locale])}</td>
            <td className="py-2.5 text-right tabular-nums">{formatMoney(p.revenueAmount, locale)}</td>
          </tr>)}</tbody>
        </table>}
      </section>
    </div>}
  </div>;
}

/** One series of columns: thin bars from one baseline, a hairline grid, a tooltip per column. */
function Columns({ series, locale }: { series: RevenuePoint[]; locale: Locale }) {
  const m = useMessages();
  const t = m.admin.reports;
  const [active, setActive] = useState<number | null>(null);
  const values = useMemo(() => series.map((p) => Number(p.revenueAmount)), [series]);
  const ticks = axisTicks(Math.max(...values, 0));
  const top = ticks[ticks.length - 1] || 1;
  const every = Math.max(1, Math.ceil(series.length / 8));
  const shown = active === null ? null : series[active];
  return <div className="mt-12 grid grid-cols-[auto_1fr] gap-x-3">
    <div className="relative h-56 text-right text-xs tabular-nums text-muted" aria-hidden="true">
      {ticks.map((tick) => <span key={tick} className="absolute right-0 -translate-y-1/2" style={{ bottom: `${(tick / top) * 100}%` }}>{compact(tick, locale)}</span>)}
    </div>
    <div className="relative h-56">
      {ticks.map((tick) => <div key={tick} aria-hidden="true" className="absolute inset-x-0 border-t border-rule" style={{ bottom: `${(tick / top) * 100}%` }} />)}
      <ul className={`absolute inset-0 flex items-end ${series.length <= 120 ? "gap-[2px]" : ""}`} aria-label={t.columnsLabel} onPointerLeave={() => setActive(null)}>
        {series.map((p, i) => {
          const label = `${periodText(p.period, locale, true)}: ${formatMoney(p.revenueAmount, locale)}, ${t.orderCount(p.orderCount)}`;
          return <li key={p.period} tabIndex={0} aria-label={label} onPointerEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}
            className="group relative flex h-full min-w-0 flex-1 cursor-default items-end justify-center outline-none">
            {values[i] > 0 && <span className={`block w-full max-w-6 rounded-t-[4px] ${active === i ? "bg-cobalt-dark" : "bg-cobalt"} group-focus-visible:outline group-focus-visible:outline-2 group-focus-visible:outline-offset-2 group-focus-visible:outline-cobalt`} style={{ height: `${(values[i] / top) * 100}%` }} />}
          </li>;
        })}
      </ul>
      {shown && active !== null && <div role="tooltip" className="pointer-events-none absolute bottom-full z-10 mb-2 -translate-x-1/2 whitespace-nowrap rounded-md bg-white px-3 py-2 text-xs shadow-lg ring-1 ring-rule"
        style={{ left: `${((active + 0.5) / series.length) * 100}%` }}>
        <p className="text-sm font-semibold text-ink">{formatMoney(shown.revenueAmount, locale)}</p>
        <p className="text-muted">{periodText(shown.period, locale, true)} · {t.orderCount(shown.orderCount)}</p>
      </div>}
    </div>
    <div />
    <div className="relative mt-2 h-4 text-xs text-muted" aria-hidden="true">
      {series.map((p, i) => (i % every === 0 || i === series.length - 1) && (i === series.length - 1 || series.length - 1 - i >= every / 2 || i === 0)
        ? <span key={p.period} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${((i + 0.5) / series.length) * 100}%` }}>{periodText(p.period, locale)}</span> : null)}
    </div>
  </div>;
}
