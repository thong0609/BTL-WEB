"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { useAdminCounts, type Outcome } from "@/components/admin/admin-counts";
import { StatusBadge } from "@/components/order-list";
import { SessionGate, type Session } from "@/components/order-session";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDateTime, formatNumber } from "@/i18n/format";
import type { Messages } from "@/i18n/messages";
import type { Product } from "@/lib/catalog";
import { createInventoryApi, inventoryError, type Stock } from "@/lib/inventory";
import { ORDER_STATUSES, formatMoney, orderGet, parsePage, userError, type OrderStatusCounts, type OrderSummary } from "@/lib/orders";

type CardKey = keyof Messages["admin"]["overview"]["cards"];
type Card = { key: CardKey; href: string; tone: "enter" | "bad" | "plain" } & ({ source: "orders"; count: (orders: OrderStatusCounts) => number } | { source: "stock" });

/** The work waiting for the admin, each card opening the list it counts. */
const CARDS: Card[] = [
  { key: "awaiting", href: "/admin/orders?status=AWAITING_CONFIRMATION", source: "orders", count: (o) => o.byStatus.AWAITING_CONFIRMATION, tone: "enter" },
  { key: "attention", href: "/admin/orders?attention=1", source: "orders", count: (o) => o.requiresAttention, tone: "bad" },
  { key: "preparing", href: "/admin/orders?status=PREPARING", source: "orders", count: (o) => o.byStatus.PREPARING, tone: "plain" },
  { key: "shipping", href: "/admin/orders?status=SHIPPING", source: "orders", count: (o) => o.byStatus.SHIPPING, tone: "plain" },
  { key: "lowStock", href: "/admin/inventory?filter=low", source: "stock", tone: "enter" },
];

type LowItem = { stock: Stock; name?: string; sku?: string };
type Lists = { revision: number; recent?: Outcome<OrderSummary[]>; low?: Outcome<LowItem[]> };

function settle<T>(promise: Promise<T>): Promise<Outcome<T>> {
  return promise.then((value) => ({ ok: true as const, value }), (error: unknown) => ({ ok: false as const, error }));
}

export default function AdminOverviewPage() {
  const m = useMessages();
  return (
    <main className="page-main">
      <h1 className="page-title">{m.admin.overview.title}</h1>
      <SessionGate admin>{(session) => <Overview session={session} />}</SessionGate>
    </main>
  );
}

function Overview({ session }: { session: Session }) {
  const m = useMessages();
  const o = m.admin.overview;
  const locale = useLocale();
  const counts = useAdminCounts();
  const [revision, setRevision] = useState(0);
  const [lists, setLists] = useState<Lists>({ revision: -1 });
  const listsLoading = lists.revision !== revision;
  const loading = listsLoading || !!counts?.loading;

  useEffect(() => {
    const controller = new AbortController();
    const send = session.request;
    const inventory = createInventoryApi(send);
    Promise.all([
      settle(orderGet("/admin/orders?page=1&pageSize=5", send, parsePage, controller.signal).then((page) => page.items)),
      // Stock rows carry only product ids; the names come from the catalog, one row at a time,
      // and a row whose product cannot be read still shows, under its id.
      settle(inventory.list({ page: 1, pageSize: 5, lowStock: true }, controller.signal).then((page) =>
        Promise.all(page.items.map((stock) =>
          send<Product>(`/admin/products/${stock.productId}`, { signal: controller.signal }).then(
            (product): LowItem => ({ stock, name: product.name, sku: product.sku }),
            (): LowItem => ({ stock }),
          ),
        )),
      )),
    ]).then(([recent, low]) => {
      if (!controller.signal.aborted) setLists({ revision, recent, low });
    });
    return () => controller.abort();
  }, [revision, session.request]);

  function refresh() {
    setRevision((n) => n + 1);
    counts?.refresh();
  }

  const orders = counts?.orders;
  const lowStock = counts?.lowStock;
  const failed = (orders && !orders.ok) || (lists.recent && !lists.recent.ok) ? o.ordersFailed : null;
  const stockFailed = (lowStock && !lowStock.ok) || (lists.low && !lists.low.ok) ? o.stockFailed : null;

  return (
    <div className="space-y-8" aria-busy={loading}>
      <div className="-mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="text-ink-soft">{o.lead}</p>
        <div className="ml-auto flex items-center gap-3">
          <p role="status" className="text-sm text-muted">
            {loading ? o.refreshing : counts?.updatedAt ? o.updatedAt(formatDateTime(counts.updatedAt, locale)) : null}
          </p>
          <button type="button" className="btn-secondary" disabled={loading} onClick={refresh}>{o.refresh}</button>
        </div>
      </div>

      {(failed || stockFailed) && (
        <div className="alert-error" role="alert">
          {[failed, stockFailed].filter(Boolean).join(" ")}{" "}
          <button type="button" className="font-semibold underline" onClick={refresh}>{o.retry}</button>
        </div>
      )}

      <section aria-labelledby="overview-todo">
        <h2 id="overview-todo" className="mb-3 text-sm font-semibold uppercase tracking-[0.12em] text-muted">{o.todo}</h2>
        <ul className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-5">
          {CARDS.map((card) => {
            const value = card.source === "stock" ? (lowStock?.ok ? lowStock.value : null) : orders?.ok ? card.count(orders.value) : null;
            const pending = !(card.source === "stock" ? lowStock : orders);
            return <li key={card.key}><StatCard card={card} value={value} pending={pending} /></li>;
          })}
        </ul>
      </section>

      {orders?.ok && (
        <section aria-labelledby="overview-status" className="panel">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="overview-status" className="font-display text-lg font-semibold text-ink">{o.byStatus}</h2>
            <p className="text-sm text-muted">{o.totalOrders(orders.value.total)}</p>
          </div>
          <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {ORDER_STATUSES.map((status) => (
              <li key={status}>
                <Link href={`/admin/orders?status=${status}`} className="flex items-center justify-between gap-3 rounded-lg border border-rule px-3 py-2.5 text-sm transition-colors hover:border-key-edge hover:bg-alu">
                  <span className="text-ink-soft">{m.orders.status[status]}</span>
                  <span className="font-semibold tabular-nums text-ink">{formatNumber(orders.value.byStatus[status], locale)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel id="overview-recent" title={o.recent} more={{ href: "/admin/orders", label: o.allOrders }}>
          {lists.recent === undefined ? <Pending /> : !lists.recent.ok ? <p className="text-sm text-bad">{userError(lists.recent.error, m)}</p> : !lists.recent.value.length ? <p className="text-sm text-muted">{o.noOrders}</p> : (
            <ul className="divide-y divide-rule">
              {lists.recent.value.map((order) => (
                <li key={order.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
                  <Link href={`/admin/orders/${order.id}`} className="text-link font-semibold">{order.orderNumber}</Link>
                  <StatusBadge status={order.status} />
                  <span className="ml-auto text-sm font-medium tabular-nums text-ink">{formatMoney(order.totalAmount, locale)}</span>
                  <span className="w-full text-xs text-muted">{formatDateTime(order.createdAt, locale)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel id="overview-low" title={o.lowStockList} more={{ href: "/admin/inventory?filter=low", label: o.allStock }}>
          {lists.low === undefined ? <Pending /> : !lists.low.ok ? <p className="text-sm text-bad">{inventoryError(lists.low.error, m)}</p> : !lists.low.value.length ? <p className="text-sm text-muted">{o.noLowStock}</p> : (
            <ul className="divide-y divide-rule">
              {lists.low.value.map(({ stock, name, sku }) => (
                <li key={stock.productId} className="flex items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-ink">{name ?? m.inventory.product(stock.productId.slice(0, 8))}</p>
                    {sku && <p className="text-xs text-muted">{sku}</p>}
                  </div>
                  <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${stock.availableQuantity <= 0 ? "bg-bad/10 text-bad" : "bg-enter/25 text-ink"}`}>
                    {o.available(stock.availableQuantity, stock.lowStockThreshold)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}

function StatCard({ card, value, pending }: { card: Card; value: number | null; pending: boolean }) {
  const m = useMessages();
  const locale = useLocale();
  const text = m.admin.overview.cards[card.key];
  const active = value !== null && value > 0;
  const accent = !active ? "before:bg-rule" : card.tone === "bad" ? "before:bg-bad" : card.tone === "enter" ? "before:bg-enter" : "before:bg-ink-soft";
  return (
    <Link
      href={card.href}
      title={m.admin.overview.open(text.title)}
      className={`panel relative flex h-full flex-col overflow-hidden transition hover:border-key-edge hover:shadow-md before:absolute before:inset-x-0 before:top-0 before:h-1 ${accent}`}
    >
      <span className="text-sm font-medium text-ink-soft">{text.title}</span>
      <span className={`mt-2 font-display text-4xl font-bold tabular-nums ${active && card.tone === "bad" ? "text-bad" : "text-ink"}`}>
        {pending ? <span className="inline-block h-9 w-12 animate-pulse rounded bg-alu align-middle" aria-hidden="true" /> : value === null ? "—" : formatNumber(value, locale)}
      </span>
      <span className="mt-1 text-xs leading-5 text-muted">{text.hint}</span>
    </Link>
  );
}

function Panel({ id, title, more, children }: { id: string; title: string; more: { href: string; label: string }; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="panel">
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h2 id={id} className="font-display text-lg font-semibold text-ink">{title}</h2>
        <Link href={more.href} className="text-link text-sm">{more.label}</Link>
      </div>
      {children}
    </section>
  );
}

function Pending() {
  return <div className="space-y-3 py-2" aria-hidden="true">{[0, 1, 2].map((n) => <div key={n} className="h-5 animate-pulse rounded bg-alu" />)}</div>;
}
