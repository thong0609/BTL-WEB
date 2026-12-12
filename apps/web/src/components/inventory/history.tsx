"use client";

import { useEffect, useState } from "react";
import type { InventoryApi, Movement, Page, Stock } from "@/lib/inventory";
import { ErrorNotice, Icon, Modal, dateTime, number } from "./ui";
import { useLocale, useMessages } from "@/i18n/client";
import type { Locale } from "@/i18n/config";

const signed = (value: number, locale: Locale) => `${value > 0 ? "+" : ""}${number(value, locale)}`;

export function History({
  stock,
  title,
  api,
  onClose,
}: {
  stock: Stock;
  title: string;
  api: InventoryApi;
  onClose: () => void;
}) {
  const m = useMessages();
  const h = m.inventory.history;
  const locale = useLocale();
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<{
    data?: Page<Movement>;
    error?: unknown;
    loading: boolean;
  }>({ loading: true });
  useEffect(() => {
    const controller = new AbortController();
    api
      .movements(stock.productId, page, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ data, loading: false });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setState({ error, loading: false });
      });
    return () => controller.abort();
  }, [api, stock.productId, page, retry]);
  function navigate(next: number) {
    setState({ loading: true });
    setPage(next);
  }
  return (
    <Modal title={h.title} subtitle={title} onClose={onClose} wide>
      <div className="inv-history-body" aria-busy={state.loading}>
        <p className="inv-help inv-history-id">
          {h.productId(stock.productId)}
        </p>
        {state.loading ? (
          <div className="inv-empty" role="status">
            <span className="inv-spinner" />
            {h.loading}
          </div>
        ) : state.error ? (
          <>
            <ErrorNotice error={state.error} />
            <button
              className="inv-button"
              onClick={() => {
                setState({ loading: true });
                setRetry((x) => x + 1);
              }}
            >
              {h.retry}
            </button>
          </>
        ) : !state.data?.items.length ? (
          <div className="inv-empty">
            <Icon name="history" size={32} />
            <h3>{h.emptyTitle}</h3>
            <p>{h.emptyText}</p>
          </div>
        ) : (
          <>
            <div className="inv-table-scroll" tabIndex={0} role="region" aria-label={h.tableAria}>
              <table className="inv-table inv-history-table">
                <caption className="inv-sr-only">{h.caption}</caption>
                <thead>
                  <tr>
                    <th>{h.when}</th>
                    <th>{h.action}</th>
                    <th>{h.onHand}</th>
                    <th>{h.reserved}</th>
                    <th>
                      {h.after}
                      <br />
                      <small>{h.afterNote}</small>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {state.data.items.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <strong>{dateTime(row.createdAt, locale)}</strong>
                        <span className="inv-history-reason">{row.reason}</span>
                      </td>
                      <td>
                        <span
                          className={`inv-badge ${row.movementType === "RECEIPT" ? "inv-badge-green" : "inv-badge-neutral"}`}
                        >
                          {Object.hasOwn(h.types, row.movementType) ? h.types[row.movementType as keyof typeof h.types] : row.movementType}
                        </span>
                      </td>
                      <td className={row.onHandDelta > 0 ? "inv-positive" : ""}>
                        {signed(row.onHandDelta, locale)}
                      </td>
                      <td>{signed(row.reservedDelta, locale)}</td>
                      <td>
                        {number(row.onHandAfter, locale)} / {number(row.reservedAfter, locale)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="inv-pagination">
              <span>{h.count(number(state.data.total, locale))}</span>
              <div>
                <button
                  onClick={() => navigate(page - 1)}
                  disabled={page === 1}
                >
                  {h.previous}
                </button>
                <span>{h.page(page)}</span>
                <button
                  onClick={() => navigate(page + 1)}
                  disabled={page * 10 >= state.data.total}
                >
                  {h.next}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
      <div className="inv-modal-actions">
        <button className="inv-button" onClick={onClose}>
          {h.close}
        </button>
      </div>
    </Modal>
  );
}
