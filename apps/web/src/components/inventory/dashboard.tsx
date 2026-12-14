"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useSiteSession } from "@/components/order-session";
import { loginUrl } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import { createInventoryApi, type Page, type Stock } from "@/lib/inventory";
import {
  createPreviewInventory,
  previewProducts,
} from "@/lib/inventory-preview";
import { History } from "./history";
import { StockForm } from "./stock-form";
import { ErrorNotice, Icon, number } from "./ui";
import { useLocale, useMessages } from "@/i18n/client";
import { INTL_LOCALE } from "@/i18n/config";

type DialogState =
  { kind: "initialize" } | { kind: "adjust" | "history"; stock: Stock };
type ListState = {
  loading: boolean;
  data?: Page<Stock>;
  error?: unknown;
  updatedAt?: Date;
};

/** Live data needs an admin session of the site; sample data works for anyone. */
function NeedsAdmin({ onPreview }: { onPreview: () => void }) {
  const m = useMessages();
  const t = m.inventory.signIn;
  const { user, anonymous } = useSiteSession();
  return (
    <div className="inv-signin">
      <div className="inv-gate-icon">
        <Icon name="box" size={28} />
      </div>
      <p className="inv-eyebrow">{t.eyebrow}</p>
      <h2>{t.title}</h2>
      <p className="inv-muted">{user ? m.session.adminOnly : anonymous ? t.lead : m.session.checking}</p>
      {anonymous && (
        <Link href={loginUrl("/admin/inventory")} className="inv-button inv-button-primary">
          {t.submit}
        </Link>
      )}
      <div className="inv-signin-preview">
        <span>{t.previewPrompt}</span>
        <button type="button" onClick={onPreview}>
          {t.preview}
        </button>
      </div>
    </div>
  );
}

export function InventoryDashboard({
  initialPreview = false,
  initialFilter = "all",
}: {
  initialPreview?: boolean;
  initialFilter?: "all" | "low";
}) {
  const m = useMessages();
  const inv = m.inventory;
  const pg = inv.page;
  const locale = useLocale();
  const [mode, setMode] = useState<"live" | "preview">(
    initialPreview ? "preview" : "live",
  );
  const [previewApi] = useState(createPreviewInventory);
  const { user } = useSiteSession();
  const { authorizedRequest } = useAuth();
  const isAdmin = user?.role === "ADMIN";
  const [state, setState] = useState<ListState>({ loading: true });
  const [filter, setFilter] = useState<string>(initialFilter);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [toast, setToast] = useState("");
  const api = useMemo(
    () =>
      mode === "preview"
        ? previewApi
        : isAdmin
          ? createInventoryApi(authorizedRequest)
          : null,
    [mode, previewApi, isAdmin, authorizedRequest],
  );
  const preview = mode === "preview";
  const labels = useMemo(
    () => new Map(previewProducts.map((p) => [p.productId, p])),
    [],
  );
  const label = (stock: Stock) =>
    preview
      ? (labels.get(stock.productId)?.name ?? stock.productId)
      : inv.product(stock.productId.slice(0, 8));

  useEffect(() => {
    if (!api) return;
    const controller = new AbortController();
    api
      .list(
        {
          page,
          pageSize,
          lowStock:
            filter === "low" ? true : filter === "healthy" ? false : undefined,
        },
        controller.signal,
      )
      .then((data) => {
        if (!controller.signal.aborted)
          setState({
            loading: false,
            data,
            updatedAt: new Date(),
          });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setState({ loading: false, error });
      });
    return () => controller.abort();
  }, [api, page, pageSize, filter, revision]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 6000);
    return () => clearTimeout(timer);
  }, [toast]);

  function refresh() {
    setState({ loading: true });
    setRevision((x) => x + 1);
  }
  function switchMode(next: "live" | "preview") {
    setMode(next);
    setDialog(null);
    setQuery("");
    setPage(1);
    setFilter("all");
    setToast("");
    setState({ loading: next === "preview" || isAdmin });
  }
  function changeFilter(next: string) {
    setFilter(next);
    setPage(1);
    setQuery("");
    setState({ loading: true });
  }
  function navigate(next: number) {
    setPage(next);
    setQuery("");
    setState({ loading: true });
  }
  const items = state.data?.items ?? [];
  const visible = items.filter((stock) =>
    `${label(stock)} ${stock.productId} ${preview ? labels.get(stock.productId)?.sku : ""}`
      .toLocaleLowerCase(locale)
      .includes(query.toLocaleLowerCase(locale).trim()),
  );
  const stats = [
    {
      label: inv.stats.items,
      value: state.data ? items.length : null,
      icon: "box" as const,
      help: inv.stats.itemsHelp,
    },
    {
      label: inv.stats.onHand,
      value: state.data
        ? items.reduce((sum, s) => sum + s.onHandQuantity, 0)
        : null,
      icon: "layers" as const,
      help: inv.stats.onHandHelp,
    },
    {
      label: inv.stats.reserved,
      value: state.data
        ? items.reduce((sum, s) => sum + s.reservedQuantity, 0)
        : null,
      icon: "history" as const,
      help: inv.stats.reservedHelp,
    },
    {
      label: inv.stats.low,
      value: state.data
        ? items.filter((s) => s.availableQuantity <= s.lowStockThreshold).length
        : null,
      icon: "alert" as const,
      help: inv.stats.lowHelp,
    },
  ];

  return (
    <div className="inv-app">
      <main id="inventory-main" className="inv-main">
          <div className="inv-page-heading">
            <div>
              <p className="inv-eyebrow">{pg.eyebrow}</p>
              <h1>
                {pg.title}<span className="inv-heading-dot">.</span>
              </h1>
              <p className="inv-muted">
                {pg.lead}
              </p>
            </div>
            <div className="inv-heading-actions">
              <button
                className="inv-button"
                onClick={() => switchMode(preview ? "live" : "preview")}
              >
                {preview ? pg.useReal : pg.tryPreview}
              </button>
              <button
                className="inv-button inv-button-primary"
                disabled={!api || state.loading}
                onClick={() => setDialog({ kind: "initialize" })}
              >
                <Icon name="plus" size={18} />
                {pg.initialize}
              </button>
            </div>
          </div>
          {preview && (
            <div className="inv-preview-banner">
              <span className="inv-preview-label">{pg.previewLabel}</span>
              <p>
                {pg.previewNote}
              </p>
            </div>
          )}
          <section
            className="inv-stat-grid"
            aria-label={inv.stats.aria}
          >
            {stats.map((stat, i) => (
              <div
                className={`inv-stat ${i === 3 ? "inv-stat-alert" : ""}`}
                key={stat.label}
              >
                <div className="inv-stat-top">
                  <span>{stat.label}</span>
                  <span className="inv-stat-icon">
                    <Icon name={stat.icon} size={19} />
                  </span>
                </div>
                <strong>
                  {stat.value === null ? "—" : number(stat.value, locale)}
                </strong>
                <small>{stat.help}</small>
              </div>
            ))}
          </section>
          {!api ? (
            <NeedsAdmin onPreview={() => switchMode("preview")} />
          ) : (
            <section className="inv-panel" aria-labelledby="inv-stock-heading">
              <div className="inv-panel-heading">
                <div>
                  <h2 id="inv-stock-heading">
                    {pg.list}{" "}
                    <span className="inv-count">
                      {state.data ? number(state.data.total, locale) : "—"}
                    </span>
                  </h2>
                  <p>{pg.formula}</p>
                </div>
                <button
                  className="inv-button inv-button-plain"
                  disabled={state.loading}
                  onClick={refresh}
                >
                  <Icon name="refresh" size={16} />
                  <span>{state.loading ? pg.loading : pg.refresh}</span>
                </button>
              </div>
              <div className="inv-toolbar">
                <div
                  className="inv-tabs"
                  role="group"
                  aria-label={pg.filterAria}
                >
                  <button
                    aria-pressed={filter === "all"}
                    onClick={() => changeFilter("all")}
                    disabled={state.loading}
                  >
                    {pg.all}
                  </button>
                  <button
                    aria-pressed={filter === "low"}
                    onClick={() => changeFilter("low")}
                    disabled={state.loading}
                  >
                    {pg.low}
                  </button>
                  <button
                    aria-pressed={filter === "healthy"}
                    onClick={() => changeFilter("healthy")}
                    disabled={state.loading}
                  >
                    {pg.healthy}
                  </button>
                </div>
                <label className="inv-search">
                  <Icon name="search" size={18} />
                  <span className="inv-sr-only">
                    {pg.searchLabel}
                  </span>
                  <input
                    type="search"
                    value={query}
                    disabled={state.loading}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={pg.searchPlaceholder}
                  />
                </label>
              </div>
              <div aria-busy={state.loading}>
                {state.loading ? (
                  <div className="inv-loading" role="status">
                    <div className="inv-skeleton-heading" />
                    {[0, 1, 2, 3, 4].map((i) => (
                      <div className="inv-skeleton-row" key={i}>
                        <span />
                        <span />
                        <span />
                      </div>
                    ))}
                    <span className="inv-sr-only">{pg.loadingStock}</span>
                  </div>
                ) : state.error ? (
                  <div className="inv-panel-message">
                    <ErrorNotice error={state.error} />
                    <button className="inv-button" onClick={refresh}>
                      {pg.retry}
                    </button>
                  </div>
                ) : !visible.length ? (
                  <div className="inv-empty">
                    <span className="inv-empty-icon">
                      <Icon name={query ? "search" : "box"} size={28} />
                    </span>
                    <h3>
                      {query
                        ? pg.noResults
                        : filter === "all"
                          ? pg.empty
                          : pg.emptyFilter}
                    </h3>
                    <p>
                      {query
                        ? pg.noResultsHint
                        : pg.emptyHint}
                    </p>
                    {query ? (
                      <button
                        className="inv-button"
                        onClick={() => setQuery("")}
                      >
                        {pg.clearSearch}
                      </button>
                    ) : (
                      <button
                        className="inv-button"
                        onClick={() =>
                          filter === "all"
                            ? setDialog({ kind: "initialize" })
                            : changeFilter("all")
                        }
                      >
                        {filter === "all" ? pg.initialize : pg.showAll}
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="inv-table-scroll" tabIndex={0} role="region" aria-label={pg.tableAria}>
                    <table className="inv-table inv-stock-table">
                      <caption className="inv-sr-only">
                        {pg.caption}
                      </caption>
                      <thead>
                        <tr>
                          <th>{pg.columns.product}</th>
                          <th>{pg.columns.onHand}</th>
                          <th>{pg.columns.reserved}</th>
                          <th>{pg.columns.available}</th>
                          <th>{pg.columns.threshold}</th>
                          <th>{pg.columns.state}</th>
                          <th>
                            <span className="inv-sr-only">{pg.columns.actions}</span>
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {visible.map((stock, i) => {
                          const low =
                            stock.availableQuantity <= stock.lowStockThreshold;
                          const product = preview
                            ? labels.get(stock.productId)
                            : undefined;
                          return (
                            <tr key={stock.productId}>
                              <td>
                                <div className="inv-product">
                                  <span
                                    className={`inv-product-art inv-product-art-${i % 4}`}
                                  >
                                    <Icon name="box" size={23} />
                                  </span>
                                  <div>
                                    <strong>{label(stock)}</strong>
                                    <span>
                                      {product
                                        ? `${product.sku} · ${product.category}`
                                        : stock.productId}
                                    </span>
                                  </div>
                                </div>
                              </td>
                              <td className="inv-cell-number">
                                {number(stock.onHandQuantity, locale)}
                              </td>
                              <td className="inv-cell-muted">
                                {number(stock.reservedQuantity, locale)}
                              </td>
                              <td>
                                <strong
                                  className={`inv-available ${low ? "inv-available-low" : ""}`}
                                >
                                  {number(stock.availableQuantity, locale)}
                                </strong>
                              </td>
                              <td className="inv-cell-muted">
                                {number(stock.lowStockThreshold, locale)}
                              </td>
                              <td>
                                <span
                                  className={`inv-badge ${stock.availableQuantity === 0 ? "inv-badge-red" : low ? "inv-badge-amber" : "inv-badge-green"}`}
                                >
                                  {stock.availableQuantity === 0
                                    ? pg.out
                                    : low
                                      ? pg.lowState
                                      : pg.ok}
                                </span>
                              </td>
                              <td>
                                <div className="inv-row-actions">
                                  <button
                                    className="inv-icon-button"
                                    aria-label={pg.historyOf(label(stock))}
                                    title={pg.viewHistory}
                                    onClick={() =>
                                      setDialog({ kind: "history", stock })
                                    }
                                  >
                                    <Icon name="history" size={18} />
                                  </button>
                                  <button
                                    className="inv-row-edit"
                                    aria-label={pg.adjustOf(label(stock))}
                                    onClick={() =>
                                      setDialog({ kind: "adjust", stock })
                                    }
                                  >
                                    <Icon name="edit" size={16} />
                                    <span>{pg.adjust}</span>
                                  </button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
              {state.data && !state.loading && (
                <div className="inv-pagination">
                  <div>
                    <span>
                      {query ? pg.matches(visible.length) : ""}
                      {state.data.total
                        ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, state.data.total)}`
                        : "0"}{" "}
                      {pg.ofItems(number(state.data.total, locale))}
                    </span>
                    <label className="inv-page-size">
                      <span className="inv-sr-only">{pg.perPageLabel}</span>
                      <select
                        value={pageSize}
                        onChange={(e) => {
                          setPageSize(Number(e.target.value));
                          navigate(1);
                        }}
                      >
                        {[10, 20, 50].map((size) => (
                          <option key={size} value={size}>
                            {pg.perPage(size)}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div>
                    <button
                      onClick={() => navigate(page - 1)}
                      disabled={page <= 1}
                    >
                      {pg.previous}
                    </button>
                    <span className="inv-page-current">{page}</span>
                    <button
                      onClick={() => navigate(page + 1)}
                      disabled={page * pageSize >= state.data.total}
                    >
                      {pg.next}
                    </button>
                  </div>
                </div>
              )}
            </section>
          )}
          <footer className="inv-footer">
            <span>
              <Icon name="check" size={15} /> {pg.reservedSafe}
            </span>
            <span>
              {state.updatedAt
                ? pg.updatedAt(state.updatedAt.toLocaleTimeString(INTL_LOCALE[locale], { hour: "2-digit", minute: "2-digit" }))
                : pg.statsNote}
            </span>
          </footer>
      </main>
      {toast && (
        <div className="inv-toast" role="status">
          <Icon name="check" />
          <span>{toast}</span>
          <button aria-label={pg.closeToast} onClick={() => setToast("")}>
            <Icon name="close" size={16} />
          </button>
        </div>
      )}
      {dialog &&
        api &&
        (dialog.kind === "history" ? (
          <History
            stock={dialog.stock}
            title={label(dialog.stock)}
            api={api}
            onClose={() => setDialog(null)}
          />
        ) : (
          <StockForm
            stock={dialog.kind === "adjust" ? dialog.stock : undefined}
            title={dialog.kind === "adjust" ? label(dialog.stock) : undefined}
            api={api}
            preview={preview}
            onClose={() => setDialog(null)}
            onConflict={() => {
              setDialog(null);
              refresh();
            }}
            onSuccess={() => {
              setToast(
                dialog.kind === "initialize"
                  ? pg.initialized
                  : pg.adjusted,
              );
              setDialog(null);
              refresh();
            }}
          />
        ))}
    </div>
  );
}
