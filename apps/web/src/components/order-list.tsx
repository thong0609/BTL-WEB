"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ORDER_STATUSES, formatMoney, orderBase, orderGet, parsePage, userError, type OrderPage, type OrderStatus } from "@/lib/orders";
import { SessionGate, type Session } from "./order-session";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDate } from "@/i18n/format";

type Filters = { initialStatus?: OrderStatus | ""; initialAttention?: boolean };
export function OrderList({ admin = false, ...filters }: { admin?: boolean } & Filters) { return <SessionGate admin={admin}>{(session) => <List session={session} admin={admin} {...filters} />}</SessionGate>; }
function List({ session, admin, initialStatus = "", initialAttention = false }: { session: Session; admin: boolean } & Filters) {
  const m = useMessages();
  const locale = useLocale();
  const [filter, setFilter] = useState<string>(initialStatus), [attention, setAttention] = useState(admin && initialAttention), [query, setQuery] = useState(""), [page, setPage] = useState(1), [reload, setReload] = useState(0);
  // The failure is kept, not its text, so it is worded in the language shown at render time.
  const [state, setState] = useState<{ data?: OrderPage; error?: { cause: unknown }; key?: string }>({});
  const params = new URLSearchParams({ page: String(page), pageSize: "20", ...(filter ? { status: filter } : {}), ...(admin && query ? { q: query } : {}), ...(attention ? { attention: "true" } : {}) });
  const path = `${orderBase(admin)}?${params}`;
  const key = `${path}:${reload}`;
  const loading = state.key !== key;
  useEffect(() => {
    const controller = new AbortController();
    orderGet(path, session.request, parsePage, controller.signal).then((data) => {
      if (!controller.signal.aborted) setState({ data, key });
    }).catch((e) => { if (!controller.signal.aborted) setState({ error: { cause: e }, key }); });
    return () => controller.abort();
  }, [path, key, session.request]);
  return <section className="panel" aria-busy={loading}>
    <div className="flex flex-wrap items-end gap-4">
      <label className="field-label">{m.orderList.status}<select className="field" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}><option value="">{m.orderList.all}</option>{ORDER_STATUSES.map((value) => <option key={value} value={value}>{m.orders.status[value]}</option>)}</select></label>
      {admin && <form onSubmit={(e) => { e.preventDefault(); setQuery(String(new FormData(e.currentTarget).get("q")).trim()); setPage(1); }} className="flex items-end gap-2"><label className="field-label">{m.orderList.searchLabel}<input name="q" className="field" maxLength={100} type="search" /></label><button className="btn-secondary">{m.orderList.search}</button></form>}
      {admin && <label className="flex items-center gap-2 pb-2.5 text-sm text-ink"><input type="checkbox" className="h-4 w-4 accent-bad" checked={attention} onChange={(e) => { setAttention(e.target.checked); setPage(1); }} />{m.orderList.attentionOnly}</label>}
      <button className="btn-secondary ml-auto" disabled={loading} onClick={() => setReload((n) => n + 1)}>{m.orderList.reload}</button>
    </div>
    <div role="status" aria-live="polite" className="mt-6">{loading && m.orderList.loading}</div>
    {!loading && state.error && <p role="alert" className="alert-error">{userError(state.error.cause, m)}</p>}
    {!loading && state.data && <>
      {!state.data.items.length ? <p className="py-8 text-center text-muted">{m.orderList.empty}</p> : <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-sm"><caption className="sr-only">{m.orderList.caption}</caption><thead className="border-b border-rule text-muted"><tr>{Object.values(m.orderList.columns).map((label) => <th key={label} className="px-3 py-4 font-medium">{label}</th>)}</tr></thead><tbody>{state.data.items.map((order) => <tr key={order.id} className="border-b border-rule"><td className="px-3 py-5"><Link href={`${orderBase(admin)}/${order.id}`} className="text-link font-semibold">{order.orderNumber}</Link></td><td className="px-3 py-5">{formatDate(order.createdAt, locale)}</td><td className="px-3 py-5"><StatusBadge status={order.status} /></td><td className="px-3 py-5">{order.paymentStatus ? m.orders.payment[order.paymentStatus] : m.orders.paymentStarting}</td><td className="px-3 py-5 whitespace-nowrap">{formatMoney(order.totalAmount, locale)}</td></tr>)}</tbody></table></div>}
      <div className="mt-6 flex items-center justify-between gap-4 text-sm"><span>{m.orderList.summary(state.data.total, page)}</span><div className="flex gap-2"><button className="btn-secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>{m.orderList.previous}</button><button className="btn-secondary" disabled={page * state.data.pageSize >= state.data.total} onClick={() => setPage(page + 1)}>{m.orderList.next}</button></div></div>
    </>}
  </section>;
}
export function StatusBadge({ status }: { status: OrderStatus }) { const m = useMessages(); return <span className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${["COMPLETED"].includes(status) ? "bg-ok/10 text-ok" : ["CANCELLED", "REJECTED"].includes(status) ? "bg-plate text-ink-soft" : "bg-enter/20 text-ink"}`}>{m.orders.status[status]}</span>; }
