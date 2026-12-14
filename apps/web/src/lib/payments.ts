import { ApiError } from "./api-client";
import { PAYMENT_METHODS, PAYMENT_STATUSES, isUuid, type OrderRequester, type PaymentMethod, type PaymentStatus } from "./orders";

/** What the customer needs to transfer the money: the payOS page, and the VietQR text to draw as a QR code. */
export type PayOsCheckout = { checkoutUrl: string; orderCode: number; qrCode: string | null; expiresAt: string | null };
export type Payment = {
  id: string;
  orderId: string;
  method: PaymentMethod;
  amount: string;
  currency: "VND";
  status: PaymentStatus;
  version: number;
  payos: PayOsCheckout | null;
};

function invalid(): never {
  throw new ApiError("Payment data is not valid", "INVALID_RESPONSE", 502);
}

function object(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== "object" || Array.isArray(v)) return invalid();
  return v as Record<string, unknown>;
}

const among = <T extends string>(list: readonly T[], v: unknown): v is T => typeof v === "string" && (list as readonly string[]).includes(v);
const text = (v: unknown): v is string => typeof v === "string";
const optionalText = (v: unknown): string | null => (v === null || v === undefined ? null : text(v) ? v : invalid());

/** Only an https payOS page may be opened from the pay page. */
function checkoutUrl(v: unknown): string {
  if (!text(v)) return invalid();
  try {
    if (new URL(v).protocol === "https:") return v;
  } catch { /* falls through */ }
  return invalid();
}

function payos(v: unknown): PayOsCheckout | null {
  if (v === null || v === undefined) return null;
  const p = object(v);
  if (typeof p.orderCode !== "number" || !Number.isSafeInteger(p.orderCode)) return invalid();
  const expiresAt = optionalText(p.expiresAt);
  if (expiresAt !== null && Number.isNaN(Date.parse(expiresAt))) return invalid();
  return { checkoutUrl: checkoutUrl(p.checkoutUrl), orderCode: p.orderCode, qrCode: optionalText(p.qrCode), expiresAt };
}

export function parsePayment(v: unknown): Payment {
  const row = object(v);
  if (!isUuid(row.id) || !isUuid(row.orderId) || !among(PAYMENT_METHODS, row.method) || !among(PAYMENT_STATUSES, row.status)) return invalid();
  if (!text(row.amount) || !/^[0-9]+$/.test(row.amount) || row.currency !== "VND" || typeof row.version !== "number") return invalid();
  return {
    id: row.id,
    orderId: row.orderId,
    method: row.method,
    amount: row.amount,
    currency: "VND",
    status: row.status,
    version: row.version,
    payos: payos(row.payos),
  };
}

export async function fetchPayment(id: string, send: OrderRequester, signal?: AbortSignal): Promise<Payment> {
  return parsePayment(await send<unknown>(`/payments/${id}`, { signal }));
}
