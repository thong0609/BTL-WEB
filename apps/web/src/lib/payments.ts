import { ApiError } from "./api-client";
import { isUuid, type OrderRequester } from "./orders";

export type PayOsCheckout = { checkoutUrl: string; orderCode: number; qrCode: string | null };
export type Payment = {
  id: string;
  orderId: string;
  method: "COD" | "SIMULATED" | "PAYOS";
  amount: string;
  currency: "VND";
  status: string;
  version: number;
  payos: PayOsCheckout | null;
};

function invalid(): never {
  throw new ApiError("Dữ liệu thanh toán không hợp lệ. Vui lòng thử tải lại.", "INVALID_RESPONSE", 502);
}

function object(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== "object" || Array.isArray(v)) return invalid();
  return v as Record<string, unknown>;
}

function text(v: unknown): v is string {
  return typeof v === "string";
}

function money(v: unknown): v is string {
  return text(v) && /^[0-9]+$/.test(v);
}

export function parsePayment(v: unknown): Payment {
  const row = object(v);
  if (!isUuid(row.id) || !isUuid(row.orderId) || !["COD", "SIMULATED", "PAYOS"].includes(row.method as string)) {
    return invalid();
  }
  if (!money(row.amount) || row.currency !== "VND" || !text(row.status) || typeof row.version !== "number") {
    return invalid();
  }
  let payos: PayOsCheckout | null = null;
  if (row.payos !== null && row.payos !== undefined) {
    const p = object(row.payos);
    if (!text(p.checkoutUrl) || typeof p.orderCode !== "number") return invalid();
    payos = {
      checkoutUrl: p.checkoutUrl,
      orderCode: p.orderCode,
      qrCode: p.qrCode === null || p.qrCode === undefined ? null : text(p.qrCode) ? p.qrCode : invalid(),
    };
  }
  return {
    id: row.id,
    orderId: row.orderId,
    method: row.method as Payment["method"],
    amount: row.amount,
    currency: "VND",
    status: row.status,
    version: row.version,
    payos,
  };
}

export async function fetchPayment(id: string, send: OrderRequester): Promise<Payment> {
  return parsePayment(await send<unknown>(`/payments/${id}`));
}
