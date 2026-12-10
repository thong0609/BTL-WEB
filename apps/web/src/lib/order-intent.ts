import { ApiError } from "./api-client";
import { parseCart, type CartItem } from "./orders";

export type PendingRequest = { key: string; path: string; body: unknown };
const prefix = "commerce.order.pending.v1:";
function storageKey(userId: string, path: string) { return `${prefix}${userId}:${path}`; }
export function readPending(storage: Storage, userId: string, path: string): PendingRequest | null {
  const raw = storage.getItem(storageKey(userId, path));
  if (!raw) return null;
  const item: unknown = JSON.parse(raw);
  if (!item || typeof item !== "object" || !("key" in item) || typeof item.key !== "string" || !("path" in item) || item.path !== path || !("body" in item)) throw new Error("Invalid pending request");
  return item as PendingRequest;
}
export async function mutate<T>(storage: Storage, userId: string, path: string, body: unknown, send: (intent: PendingRequest) => Promise<T>): Promise<T> {
  const old = readPending(storage, userId, path);
  if (old && JSON.stringify(old.body) !== JSON.stringify(body)) throw new Error("PENDING_REQUEST_CHANGED");
  const intent = old ?? { key: crypto.randomUUID(), path, body };
  // Saving must succeed before HTTP. A timeout or invalid success response keeps the intent.
  storage.setItem(storageKey(userId, path), JSON.stringify(intent));
  try {
    const result = await send(intent);
    storage.removeItem(storageKey(userId, path));
    return result;
  } catch (error) {
    if (error instanceof ApiError && [400, 401, 403, 404, 409].includes(error.status) && error.code !== "INVALID_RESPONSE") storage.removeItem(storageKey(userId, path));
    throw error;
  }
}
export function clearOrderSession(storage: Storage) {
  for (let i = storage.length - 1; i >= 0; i--) {
    const key = storage.key(i);
    if (key?.startsWith(prefix)) storage.removeItem(key);
  }
}
export const cartKey = "commerce.cart.v1";
export const maxCartLines = 50;
export const maxLineQuantity = 999;
export function saveCart(items: { productId: string; quantity: number }[]) {
  sessionStorage.setItem(cartKey, JSON.stringify(items));
  window.dispatchEvent(new Event("commerce:cart-changed"));
}
/** Saved cart lines; unreadable or tampered data counts as an empty cart. */
export function readCart(storage: Storage): CartItem[] {
  try { return parseCart(JSON.parse(storage.getItem(cartKey) ?? "[]")); } catch { return []; }
}
export type AddToCartResult = { items: CartItem[]; quantity: number; capped: boolean };
/** Adds to an existing line (capped at the order limit) or appends a new one. */
export function addToCart(storage: Storage, productId: string, quantity: number): AddToCartResult {
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > maxLineQuantity) throw new Error("INVALID_QUANTITY");
  const items = readCart(storage);
  const line = items.find((item) => item.productId === productId);
  if (!line && items.length >= maxCartLines) throw new Error("CART_FULL");
  const wanted = (line?.quantity ?? 0) + quantity;
  const next = Math.min(wanted, maxLineQuantity);
  const updated = line ? items.map((item) => item === line ? { ...item, quantity: next } : item) : [...items, { productId, quantity: next }];
  parseCart(updated);
  storage.setItem(cartKey, JSON.stringify(updated));
  return { items: updated, quantity: next, capped: next < wanted };
}
