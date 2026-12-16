import { ApiError, apiRequest } from "./api-client";
import { ORDER_STATUSES, PAYMENT_METHODS, PAYMENT_STATUSES, object, type OrderStatus, type PaymentMethod, type PaymentStatus } from "./orders";

/** Finding an order without signing in (DEC-32): the order number and the delivery phone. */
export type TrackedOrder = {
  orderNumber: string; status: OrderStatus; paymentMethod: PaymentMethod; paymentStatus: PaymentStatus | null; recipientName: string | null;
  items: { name: string; quantity: number; lineTotalAmount: string }[];
  subtotalAmount: string; shippingFeeAmount: string; discountAmount: string; totalAmount: string; currency: "VND"; createdAt: string;
  history: { toStatus: OrderStatus; createdAt: string }[];
};

const invalid = (): never => { throw new ApiError("Order data is not valid", "INVALID_RESPONSE", 502); };
const str = (v: unknown): v is string => typeof v === "string";
const money = (v: unknown): v is string => str(v) && /^[0-9]+$/.test(v);
const among = <T extends string>(list: readonly T[], v: unknown): v is T => str(v) && (list as readonly string[]).includes(v);

export function parseTrackedOrder(v: unknown): TrackedOrder {
  const row = object(v);
  if (!str(row.orderNumber) || !among(ORDER_STATUSES, row.status) || !among(PAYMENT_METHODS, row.paymentMethod) || !(row.paymentStatus === null || among(PAYMENT_STATUSES, row.paymentStatus))
    || !(row.recipientName === null || str(row.recipientName)) || !Array.isArray(row.items) || !Array.isArray(row.history) || !str(row.createdAt) || row.currency !== "VND"
    || ![row.subtotalAmount, row.shippingFeeAmount, row.discountAmount, row.totalAmount].every(money)) return invalid();
  const items = row.items.map((raw) => {
    const item = object(raw);
    if (!str(item.name) || !Number.isInteger(item.quantity) || !money(item.lineTotalAmount)) return invalid();
    return { name: item.name, quantity: item.quantity as number, lineTotalAmount: item.lineTotalAmount };
  });
  const history = row.history.map((raw) => {
    const step = object(raw);
    if (!among(ORDER_STATUSES, step.toStatus) || !str(step.createdAt)) return invalid();
    return { toStatus: step.toStatus, createdAt: step.createdAt };
  });
  return {
    orderNumber: row.orderNumber, status: row.status, paymentMethod: row.paymentMethod, paymentStatus: row.paymentStatus as PaymentStatus | null, recipientName: row.recipientName,
    items, history, subtotalAmount: row.subtotalAmount as string, shippingFeeAmount: row.shippingFeeAmount as string, discountAmount: row.discountAmount as string,
    totalAmount: row.totalAmount as string, currency: "VND", createdAt: row.createdAt,
  };
}

/** What is wrong with the form before anything is sent. */
export function trackProblem(orderNumber: string, phone: string): "number" | "phone" | null {
  const number = orderNumber.replace(/[\s#-]/g, "");
  if (!/^[0-9a-fA-F]{8,64}$/.test(number)) return "number";
  const digits = phone.replace(/\D/g, "");
  return digits.length >= 8 && digits.length <= 15 ? null : "phone";
}

export async function trackOrder(orderNumber: string, phone: string, signal?: AbortSignal): Promise<TrackedOrder> {
  return parseTrackedOrder(await apiRequest<unknown>("/order-lookup", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ orderNumber: orderNumber.trim(), phone: phone.trim() }), signal,
  }));
}
