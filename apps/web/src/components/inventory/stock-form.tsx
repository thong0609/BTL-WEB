"use client";

import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "@/lib/api-client";
import {
  InventoryAttempt,
  MAX_INTEGER,
  UUID_PATTERN,
  unknownOutcome,
  type InventoryApi,
  type Stock,
  type StockAdjustment,
  type StockCreate,
} from "@/lib/inventory";
import { previewProducts } from "@/lib/inventory-preview";
import { ErrorNotice, Icon, Modal, number } from "./ui";
import { useLocale, useMessages } from "@/i18n/client";

export function StockForm({
  stock,
  title,
  api,
  preview,
  onClose,
  onSuccess,
  onConflict,
}: {
  stock?: Stock;
  title?: string;
  api: InventoryApi;
  preview: boolean;
  onClose: () => void;
  onSuccess: (stock: Stock) => void;
  onConflict: () => void;
}) {
  const m = useMessages();
  const t = m.inventory.form;
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [uncertain, setUncertain] = useState(false);
  const [direction, setDirection] = useState("receipt");
  const [quantity, setQuantity] = useState("");
  const attempt = useRef<InventoryAttempt | null>(null);
  const sending = useRef(false);
  const delta = (direction === "receipt" ? 1 : -1) * Number(quantity);
  const next = stock ? stock.onHandQuantity + delta : 0;
  const belowReserved = !!stock && next < stock.reservedQuantity;
  const conflict =
    error instanceof ApiError &&
    ["STOCK_VERSION_CONFLICT", "IDEMPOTENCY_CONFLICT"].includes(error.code);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending.current || conflict) return;
    const fields = new FormData(event.currentTarget);
    let body: StockCreate | StockAdjustment;
    if (uncertain && attempt.current) body = attempt.current.body;
    else if (stock) {
      if (
        !Number.isInteger(delta) ||
        delta === 0 ||
        Math.abs(delta) > MAX_INTEGER ||
        belowReserved ||
        next > MAX_INTEGER
      )
        return;
      body = {
        productId: stock.productId,
        delta,
        reason: String(fields.get("reason")).trim(),
        expectedVersion: stock.version,
      };
    } else {
      const productId = String(fields.get("productId")).trim();
      if (!UUID_PATTERN.test(productId)) {
        setError(
          new ApiError("Product ID must be a UUID", "INVALID_PRODUCT_ID", 400),
        );
        return;
      }
      body = { productId, lowStockThreshold: Number(fields.get("threshold")) };
    }
    if (
      !attempt.current ||
      JSON.stringify(attempt.current.body) !== JSON.stringify(body)
    )
      attempt.current = new InventoryAttempt(body);
    sending.current = true;
    setBusy(true);
    setError(undefined);
    try {
      const result =
        "delta" in body
          ? await api.adjust(body, attempt.current.key)
          : await api.initialize(body, attempt.current.key);
      onSuccess(result);
    } catch (cause) {
      setError(cause);
      setUncertain(unknownOutcome(cause));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  return (
    <Modal
      title={stock ? t.adjustTitle : t.initTitle}
      subtitle={
        stock
          ? title
          : t.initLead
      }
      onClose={onClose}
      locked={busy || uncertain}
    >
      <form onSubmit={submit} className="inv-form">
        <fieldset disabled={busy || uncertain || conflict}>
          {stock ? (
            <>
              <div className="inv-stock-summary">
                <div>
                  <span>{t.onHand}</span>
                  <strong>{number(stock.onHandQuantity, locale)}</strong>
                </div>
                <div>
                  <span>{t.reserved}</span>
                  <strong>{number(stock.reservedQuantity, locale)}</strong>
                </div>
                <div>
                  <span>{t.available}</span>
                  <strong>{number(stock.availableQuantity, locale)}</strong>
                </div>
              </div>
              <div
                className="inv-segment"
                role="group"
                aria-label={t.kind}
              >
                <button
                  type="button"
                  aria-pressed={direction === "receipt"}
                  onClick={() => setDirection("receipt")}
                >
                  <Icon name="plus" /> {t.receive}
                </button>
                <button
                  type="button"
                  aria-pressed={direction === "reduce"}
                  onClick={() => setDirection("reduce")}
                >
                  <Icon name="edit" /> {t.reduce}
                </button>
              </div>
              <label>
                {t.quantity}
                <input
                  type="number"
                  min="1"
                  max={MAX_INTEGER}
                  step="1"
                  required
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  placeholder={t.quantityPlaceholder}
                  autoFocus
                />
              </label>
              <label>
                {t.reason}
                <textarea
                  name="reason"
                  required
                  maxLength={1000}
                  rows={3}
                  placeholder={t.reasonPlaceholder}
                  onChange={(e) =>
                    e.target.setCustomValidity(
                      e.target.value.trim() ? "" : t.reasonRequired,
                    )
                  }
                />
              </label>
              <div
                className={`inv-after ${belowReserved ? "inv-after-error" : ""}`}
              >
                <span>{t.after}</span>
                <strong>{number(next, locale)}</strong>
              </div>
              {belowReserved ? (
                <p className="inv-field-error" role="alert">
                  {t.belowReserved(number(stock.reservedQuantity, locale))}
                </p>
              ) : (
                <p className="inv-help">
                  {t.reservedNote}
                </p>
              )}
            </>
          ) : (
            <>
              {preview ? (
                <label>
                  {t.product}
                  <select name="productId" required defaultValue="">
                    <option value="" disabled>
                      {t.chooseProduct}
                    </option>
                    {previewProducts.map((p) => (
                      <option key={p.productId} value={p.productId}>
                        {p.sku} · {p.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <label>
                  {t.productId}
                  <input
                    name="productId"
                    required
                    pattern={UUID_PATTERN.source}
                    placeholder={t.productIdPlaceholder}
                    autoFocus
                  />
                  <span className="inv-help">
                    {t.productIdHelp}
                  </span>
                </label>
              )}
              <label>
                {t.threshold}
                <input
                  type="number"
                  name="threshold"
                  min="0"
                  max={MAX_INTEGER}
                  step="1"
                  defaultValue="5"
                  required
                />
                <span className="inv-help">
                  {t.thresholdHelp}
                </span>
              </label>
              <div className="inv-info">
                <Icon name="box" />
                <p>
                  {t.initNoteBefore} <strong>{t.initNoteAdjust}</strong>{" "}
                  {t.initNoteAfter}
                </p>
              </div>
            </>
          )}
        </fieldset>
        {error !== undefined && <ErrorNotice error={error} />}
        {uncertain && (
          <p className="inv-help" role="status">
            {t.uncertain}
          </p>
        )}
        <div className="inv-modal-actions">
          <button
            type="button"
            className="inv-button inv-button-plain"
            onClick={onClose}
            disabled={busy || uncertain}
          >
            {t.cancel}
          </button>
          {conflict ? (
            <button
              type="button"
              className="inv-button inv-button-primary"
              onClick={onConflict}
            >
              {t.closeReload}
            </button>
          ) : (
            <button
              className="inv-button inv-button-primary"
              type="submit"
              disabled={
                busy ||
                (!uncertain &&
                  (belowReserved || (!!stock && (!quantity || delta === 0))))
              }
            >
              {busy
                ? t.saving
                : uncertain
                  ? t.recheck
                  : stock
                    ? t.confirm
                    : t.initialize}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
