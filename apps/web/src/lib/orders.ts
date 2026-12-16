import type { Locale } from "@/i18n/config";
import { formatMoney as formatAmount } from "@/i18n/format";
import type { Messages } from "@/i18n/messages";
import { ApiError } from "./api-client";

// The codes Order uses. Their labels live in the dictionaries (orders.status, orders.actions, orders.payment).
export const ORDER_STATUSES = ["PROCESSING", "AWAITING_CONFIRMATION", "PREPARING", "SHIPPING", "COMPLETED", "CANCELLING", "CANCELLED", "REJECTED"] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];
export const ORDER_ACTIONS = ["CONFIRM", "CANCEL", "DISPATCH", "COMPLETE", "RECORD_EXCEPTION"] as const;
export type OrderAction = (typeof ORDER_ACTIONS)[number];
export const PAYMENT_STATUSES = ["PENDING", "AWAITING_COLLECTION", "SUCCEEDED", "FAILED", "REFUND_PENDING", "REFUNDED", "CANCELLED"] as const;
export type PaymentStatus = (typeof PAYMENT_STATUSES)[number];
export const PAYMENT_METHODS = ["COD", "SIMULATED", "PAYOS"] as const;
export type PaymentMethod = (typeof PAYMENT_METHODS)[number];
const among = <T extends string>(list: readonly T[], v: unknown): v is T => typeof v === "string" && (list as readonly string[]).includes(v);
export type CartItem = { productId: string; quantity: number };
export type QuoteItem = CartItem & { sku: string; name: string; unitPriceAmount: string; lineTotalAmount: string; catalogVersion: number };
/** totalAmount = subtotalAmount − discountAmount + shippingFeeAmount; a coupon never discounts the fee. */
export const SHIPPING_ZONES = ["SAME_PROVINCE", "SAME_REGION", "OTHER_REGION"] as const;
export type ShippingZone = typeof SHIPPING_ZONES[number];
/**
 * The fee is that of the province (DEC-24): shippingZone is null when none was sent, and the fee is
 * then the highest. Goods from freeShippingMinSubtotalAmount ship free.
 */
export type Quote = { items: QuoteItem[]; subtotalAmount: string; shippingFeeAmount: string; discountAmount: string; couponCode: string | null; totalAmount: string; currency: "VND"; quotedAt: string; shippingZone?: ShippingZone | null; freeShippingMinSubtotalAmount?: string | null };
/** The recipient as stored on an order: the full address, and the codes (null on older orders). */
export type Recipient = { name: string; phone: string; address: string; provinceCode?: string | null; wardCode?: string | null };
/** What checkout sends: a ward of a province (2025 unit codes) and the street. */
export type RecipientInput = { name: string; phone: string; provinceCode: string; wardCode: string; streetAddress: string };
export type CreateOrder = { items: (CartItem & { expectedUnitPriceAmount: string; expectedCatalogVersion: number })[]; expectedShippingFeeAmount: string; recipient: RecipientInput; paymentMethod: PaymentMethod; note: string; locale: Locale; couponCode?: string; expectedDiscountAmount?: string };
export type OrderSummary = { id: string; orderNumber: string; status: OrderStatus; paymentStatus: PaymentStatus | null; totalAmount: string; currency: "VND"; createdAt: string };
export type OrderPage = { items: OrderSummary[]; page: number; pageSize: number; total: number };
export type OrderStatusCounts = { byStatus: Record<OrderStatus, number>; requiresAttention: number; total: number };
export type Order = Omit<Quote, "quotedAt"> & OrderSummary & {
  customerId: string; paymentMethod: PaymentMethod; paymentId: string | null; recipient: Recipient; note: string | null;
  workflow: { phase: string; state: string; requiresAttention: boolean };
  history: { fromStatus: OrderStatus | null; toStatus: OrderStatus; reason: string | null; createdAt: string }[];
  allowedActions: OrderAction[];
};
export type Accepted = { orderId: string; orderNumber: string; status: OrderStatus };
export type ActionResult = { orderId: string; status: OrderStatus; workflowState: string };
export const isUuid = (v: unknown): v is string => typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
function invalid(): never { throw new ApiError("Order data is not valid", "INVALID_RESPONSE", 502); }
export function object(v: unknown): Record<string, unknown> { if (!v || typeof v !== "object" || Array.isArray(v)) return invalid(); return v as Record<string, unknown>; }
function text(v: unknown): v is string { return typeof v === "string"; }
function integer(v: unknown, min = 0): v is number { return typeof v === "number" && Number.isSafeInteger(v) && v >= min; }
function date(v: unknown): boolean { return text(v) && !Number.isNaN(Date.parse(v)); }
function money(v: unknown): v is string { return text(v) && /^[0-9]+$/.test(v) && BigInt(v) <= BigInt("9223372036854775807"); }
function status(v: unknown): v is OrderStatus { return among(ORDER_STATUSES, v); }
function payment(v: unknown): boolean { return v === null || among(PAYMENT_STATUSES, v); }
export function parseCart(v: unknown): CartItem[] {
  if (!Array.isArray(v) || v.length > 50) return invalid();
  const ids = new Set<string>();
  return v.map((raw) => {
    const row = object(raw);
    if (!isUuid(row.productId) || !integer(row.quantity, 1) || row.quantity > 999 || ids.has(row.productId)) return invalid();
    ids.add(row.productId);
    return { productId: row.productId, quantity: row.quantity };
  });
}
function priced(v: unknown) {
  const row = object(v);
  if (!Array.isArray(row.items) || !row.items.length) return invalid();
  parseCart(row.items);
  let sum = BigInt(0);
  const skus = new Set<string>();
  for (const raw of row.items) {
    const item = object(raw);
    if (!text(item.sku) || skus.has(item.sku) || !text(item.name) || !money(item.unitPriceAmount) || !money(item.lineTotalAmount) || !integer(item.catalogVersion)) return invalid();
    skus.add(item.sku);
    if (BigInt(item.unitPriceAmount) * BigInt(item.quantity as number) !== BigInt(item.lineTotalAmount)) return invalid();
    sum += BigInt(item.lineTotalAmount);
  }
  // Answers from before coupons have neither field: no code, nothing off.
  if (row.discountAmount === undefined) row.discountAmount = "0";
  if (row.couponCode === undefined) row.couponCode = null;
  if (!money(row.discountAmount) || (row.couponCode !== null && !text(row.couponCode)) || (row.couponCode === null && row.discountAmount !== "0")) return invalid();
  if (!money(row.subtotalAmount) || !money(row.shippingFeeAmount) || !money(row.totalAmount) || row.currency !== "VND" || sum !== BigInt(row.subtotalAmount) || BigInt(row.discountAmount) > sum || sum - BigInt(row.discountAmount) + BigInt(row.shippingFeeAmount) !== BigInt(row.totalAmount)) return invalid();
  return row;
}
export function parseQuote(v: unknown): Quote {
  const row = priced(v);
  const free = row.freeShippingMinSubtotalAmount;
  if (!date(row.quotedAt) || (row.shippingZone != null && !among(SHIPPING_ZONES, row.shippingZone)) || (free != null && !money(free))) return invalid();
  return row as Quote;
}
/** How much more of goods ships free; null when there is no offer or it is reached. */
export function freeShippingGap(quote: Pick<Quote, "subtotalAmount" | "freeShippingMinSubtotalAmount">): string | null {
  const from = quote.freeShippingMinSubtotalAmount;
  if (from == null) return null;
  const gap = BigInt(from) - BigInt(quote.subtotalAmount);
  return gap > BigInt(0) ? gap.toString() : null;
}
function summary(v: unknown): OrderSummary {
  const row = object(v);
  if (!isUuid(row.id) || !text(row.orderNumber) || !status(row.status) || !payment(row.paymentStatus) || !money(row.totalAmount) || row.currency !== "VND" || !date(row.createdAt)) return invalid();
  return row as OrderSummary;
}
export function parsePage(v: unknown): OrderPage {
  const row = object(v);
  if (!Array.isArray(row.items) || !integer(row.page, 1) || !integer(row.pageSize, 1) || row.pageSize > 100 || !integer(row.total) || row.items.length > row.pageSize || row.items.length > row.total) return invalid();
  row.items.forEach(summary); return row as OrderPage;
}
export function parseStatusCounts(v: unknown): OrderStatusCounts {
  const row = object(v);
  const byStatus = object(row.byStatus);
  if (!integer(row.requiresAttention) || !integer(row.total) || !ORDER_STATUSES.every((s) => integer(byStatus[s]))) return invalid();
  if (ORDER_STATUSES.reduce((sum, s) => sum + (byStatus[s] as number), 0) !== row.total) return invalid();
  return { byStatus: Object.fromEntries(ORDER_STATUSES.map((s) => [s, byStatus[s]])) as Record<OrderStatus, number>, requiresAttention: row.requiresAttention, total: row.total };
}
export function parseOrder(v: unknown): Order {
  const row = priced(v); summary(row);
  const who = object(row.recipient), flow = object(row.workflow);
  const code = (v: unknown) => v === undefined || v === null || text(v);
  if (!isUuid(row.customerId) || (row.paymentId !== null && !isUuid(row.paymentId)) || !among(PAYMENT_METHODS, row.paymentMethod) || !text(who.name) || !text(who.phone) || !text(who.address) || !code(who.provinceCode) || !code(who.wardCode) || (row.note !== null && !text(row.note)) || !["CHECKOUT", "IDLE", "CANCELLATION", "DISPATCH", "COMPLETION"].includes(flow.phase as string) || !["RUNNING", "WAITING", "DONE", "NEEDS_ATTENTION"].includes(flow.state as string) || typeof flow.requiresAttention !== "boolean" || !Array.isArray(row.allowedActions) || !row.allowedActions.every((a) => among(ORDER_ACTIONS, a)) || !Array.isArray(row.history)) return invalid();
  for (const raw of row.history) {
    const h = object(raw);
    if ((h.fromStatus !== null && !status(h.fromStatus)) || !status(h.toStatus) || (h.reason !== null && !text(h.reason)) || !date(h.createdAt)) return invalid();
  }
  return row as Order;
}
export function parseAccepted(v: unknown): Accepted { const row = object(v); if (!isUuid(row.orderId) || !text(row.orderNumber) || !status(row.status)) return invalid(); return row as Accepted; }
export function parseAction(v: unknown): ActionResult { const row = object(v); if (!isUuid(row.orderId) || !status(row.status) || !["RUNNING", "WAITING", "DONE", "NEEDS_ATTENTION"].includes(row.workflowState as string)) return invalid(); return row as ActionResult; }
export function formatMoney(amount: string, locale: Locale) { return money(amount) ? formatAmount(amount, locale) : "—"; }
/** A payOS order whose customer still has to transfer the money. */
export function awaitingTransfer(order: Order): boolean { return order.paymentMethod === "PAYOS" && order.status === "PROCESSING" && order.paymentStatus === "PENDING"; }
/** Reads a payment method from form data or a stored request; anything unknown is COD. */
export function paymentMethodOf(v: unknown): PaymentMethod { return among(PAYMENT_METHODS, v) ? v : "COD"; }
/** `locale` is the language the page is in: Order writes the order emails in it. */
export function createPayload(quote: Quote, recipient: RecipientInput, paymentMethod: PaymentMethod, note: string, locale: Locale): CreateOrder {
  const body: CreateOrder = { items: quote.items.map((i) => ({ productId: i.productId, quantity: i.quantity, expectedUnitPriceAmount: i.unitPriceAmount, expectedCatalogVersion: i.catalogVersion })), expectedShippingFeeAmount: quote.shippingFeeAmount, recipient, paymentMethod, note, locale };
  // The discount the customer saw: Order answers PRICE_CHANGED if the code now gives another one.
  if (quote.couponCode) { body.couponCode = quote.couponCode; body.expectedDiscountAmount = quote.discountAmount; }
  return body;
}
export function orderBase(admin: boolean) { return admin ? "/admin/orders" : "/orders"; }
export function actionPath(id: string, action: OrderAction, admin: boolean) {
  if (!isUuid(id) || (!admin && action !== "CANCEL")) throw new Error("Invalid action");
  const segment = { CONFIRM: "confirm", CANCEL: "cancel", DISPATCH: "dispatch", COMPLETE: "complete", RECORD_EXCEPTION: "exceptions" }[action];
  return `${orderBase(admin)}/${id}/${segment}`;
}
export function shouldPoll(order: Order) { return order.workflow.phase !== "IDLE" && !["COMPLETED", "CANCELLED", "REJECTED"].includes(order.status); }
type KnownCode = keyof Omit<Messages["orders"]["errors"], "pendingChanged" | "generic" | "authNotConnected" | "notAvailable" | "noAnswer" | "unfinished" | "reference">;
const KNOWN_CODES: readonly KnownCode[] = ["AUTH_UNAVAILABLE", "AUTH_INVALID", "FORBIDDEN", "NOT_FOUND", "ORDER_STATE_CONFLICT", "PRICE_CHANGED", "DEPENDENCY_UNAVAILABLE", "UPSTREAM_TIMEOUT", "VALIDATION_ERROR", "IDEMPOTENCY_CONFLICT", "EMAIL_NOT_VERIFIED"];
export const COUPON_ERRORS = ["COUPON_INVALID", "COUPON_EXPIRED", "COUPON_USED_UP", "COUPON_LIMIT_REACHED", "COUPON_MIN_SUBTOTAL"] as const;
/** Order refused the code: why, in the page's language; null when the error is about something else. */
export function couponError(error: unknown, m: Messages, locale: Locale): string | null {
  if (!(error instanceof ApiError) || !among(COUPON_ERRORS, error.code)) return null;
  const t = m.checkout.coupon.errors;
  if (error.code !== "COUPON_MIN_SUBTOTAL") return t[error.code];
  const min = (error.details as { minSubtotalAmount?: unknown } | undefined)?.minSubtotalAmount;
  return money(min) ? t.COUPON_MIN_SUBTOTAL(formatMoney(min, locale)) : t.minSubtotalUnknown;
}
/** What the customer typed, as Order stores codes: trimmed, upper case. Null when it cannot be a code. */
export function normalizeCouponCode(input: string): string | null {
  const code = input.trim().toUpperCase();
  return /^[A-Z0-9][A-Z0-9_-]{2,31}$/.test(code) ? code : null;
}
export function userError(error: unknown, m: Messages, context: "order" | "auth" = "order"): string {
  const t = m.orders.errors;
  if (!(error instanceof ApiError)) return error instanceof Error && error.message === "PENDING_REQUEST_CHANGED" ? t.pendingChanged : t.generic;
  if (context === "auth" && error.status === 404) return t.authNotConnected;
  const text = among(KNOWN_CODES, error.code) ? t[error.code] : error.status === 404 ? t.notAvailable : error.status === 0 ? t.noAnswer : t.unfinished;
  return error.requestId ? `${text} ${t.reference(error.requestId)}` : text;
}
export type RecipientField = keyof RecipientInput;
export const RECIPIENT_FIELDS: readonly RecipientField[] = ["name", "phone", "provinceCode", "wardCode", "streetAddress"];
/** Which fields are wrong; the text for each is m.orders.recipient[field]. */
export type RecipientErrors = Partial<Record<RecipientField, true>>;
/** Same limits as Order's RecipientInput schema, checked before sending. */
export const recipientRules = { nameMax: 150, streetMin: 3, streetMax: 300, phone: /^\+?[0-9]{8,15}$/ } as const;
/** Trims every field and removes the spaces, dots, dashes and brackets people type in phone numbers. */
export function normalizeRecipient(input: RecipientInput): RecipientInput {
  return { name: input.name.trim(), phone: input.phone.replace(/[\s.()-]/g, ""), provinceCode: input.provinceCode.trim(), wardCode: input.wardCode.trim(), streetAddress: input.streetAddress.trim() };
}
/** Field errors for a normalized recipient; empty when Order would accept it. `isWardOf` checks the unit list. */
export function recipientErrors(r: RecipientInput, isWardOf: (provinceCode: string, wardCode: string) => boolean = () => true): RecipientErrors {
  const errors: RecipientErrors = {};
  if (!r.name || r.name.length > recipientRules.nameMax) errors.name = true;
  if (!recipientRules.phone.test(r.phone)) errors.phone = true;
  if (!/^[0-9]{2}$/.test(r.provinceCode)) errors.provinceCode = true;
  else if (!/^[0-9]{5}$/.test(r.wardCode) || !isWardOf(r.provinceCode, r.wardCode)) errors.wardCode = true;
  const street = [...r.streetAddress].length;
  if (street < recipientRules.streetMin || street > recipientRules.streetMax) errors.streetAddress = true;
  return errors;
}
/** Which recipient fields a VALIDATION_ERROR names (details.fields[].field like "body.recipient.phone"). */
export function serverRecipientErrors(error: unknown): RecipientErrors {
  if (!(error instanceof ApiError) || error.code !== "VALIDATION_ERROR") return {};
  const fields = (error.details as { fields?: unknown } | undefined)?.fields;
  const errors: RecipientErrors = {};
  if (!Array.isArray(fields)) return errors;
  for (const item of fields) {
    const path = typeof item === "object" && item !== null && "field" in item ? String(item.field) : "";
    const match = /(?:^|\.)recipient\.(name|phone|provinceCode|wardCode|streetAddress)$/.exec(path);
    if (match) errors[match[1] as RecipientField] = true;
    // A ward of another province fails the whole recipient: point at the ward.
    else if (/(?:^|\.)recipient$/.test(path)) errors.wardCode = true;
  }
  return errors;
}
/** Sends with the signed-in user's Bearer token (the shared session's authorizedRequest). */
export type OrderRequester = <T>(path: string, init?: Omit<RequestInit, "signal"> & { signal?: AbortSignal; timeoutMs?: number }) => Promise<T>;
/** Placing/changing an order waits on several services; stay just under the web proxy's 30 s and above the gateway's 25 s. */
export const orderWriteTimeoutMs = 28_000;
export async function orderGet<T>(path: string, send: OrderRequester, parse: (v: unknown) => T, signal?: AbortSignal): Promise<T> {
  return parse(await send<unknown>(path, { signal }));
}
export async function orderPost<T>(path: string, send: OrderRequester, body: unknown, parse: (v: unknown) => T, key?: string): Promise<T> {
  return parse(await send<unknown>(path, { method: "POST", timeoutMs: orderWriteTimeoutMs, headers: { "Content-Type": "application/json", ...(key ? { "Idempotency-Key": key } : {}) }, body: JSON.stringify(body) }));
}
