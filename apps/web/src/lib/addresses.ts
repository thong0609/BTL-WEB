import { ApiError } from "./api-client";
import { isUuid, normalizeRecipient, object, recipientErrors, type OrderRequester, type RecipientErrors, type RecipientInput } from "./orders";

/**
 * The address book kept by Identity (/users/me/addresses): at most ADDRESS_LIMIT addresses for
 * each customer, one of them the default. Orders copy an address; they never point at one.
 */
export const ADDRESS_LIMIT = 10;
export type Address = {
  id: string; label: string | null; recipientName: string; phone: string;
  provinceCode: string; provinceName: string | null; wardCode: string; wardName: string | null;
  streetAddress: string; fullAddress: string | null; isDefault: boolean;
  /** False when the ward is no longer in the unit list: the address must be edited before use. */
  current: boolean;
  createdAt: string; updatedAt: string;
};
export type AddressInput = { label: string | null; recipientName: string; phone: string; provinceCode: string; wardCode: string; streetAddress: string; isDefault?: boolean };
export type AddressField = "label" | "recipientName" | "phone" | "provinceCode" | "wardCode" | "streetAddress";
export type AddressErrors = Partial<Record<AddressField, true>>;
export const labelMax = 40;

const invalid = (): never => { throw new Error("INVALID_RESPONSE"); };
const str = (v: unknown): v is string => typeof v === "string";
const strOrNull = (v: unknown) => v === null || str(v);

export function parseAddress(v: unknown): Address {
  const row = object(v);
  if (!isUuid(row.id) || !strOrNull(row.label) || !str(row.recipientName) || !str(row.phone) || !str(row.provinceCode) || !strOrNull(row.provinceName) || !str(row.wardCode) || !strOrNull(row.wardName) || !str(row.streetAddress) || !strOrNull(row.fullAddress) || typeof row.isDefault !== "boolean" || typeof row.current !== "boolean" || !str(row.createdAt) || !str(row.updatedAt)) return invalid();
  return row as Address;
}
export function parseAddressList(v: unknown): Address[] {
  const items = object(v).items;
  if (!Array.isArray(items)) return invalid();
  return items.map(parseAddress);
}

/** The order recipient an address gives: what checkout fills in when it is chosen. */
export function recipientOf(a: Address): RecipientInput {
  return { name: a.recipientName, phone: a.phone, provinceCode: a.provinceCode, wardCode: a.wardCode, streetAddress: a.streetAddress };
}
/** The book entry for what was typed at checkout. */
export function addressOf(r: RecipientInput, label: string | null = null): AddressInput {
  return { label, recipientName: r.name, phone: r.phone, provinceCode: r.provinceCode, wardCode: r.wardCode, streetAddress: r.streetAddress };
}
/** Trimmed fields and a bare phone number, the same rules as an order's recipient. */
export function normalizeAddress(input: AddressInput): AddressInput {
  const r = normalizeRecipient({ name: input.recipientName, phone: input.phone, provinceCode: input.provinceCode, wardCode: input.wardCode, streetAddress: input.streetAddress });
  const label = (input.label ?? "").trim();
  return { ...addressOf(r, label || null), ...(input.isDefault === undefined ? {} : { isDefault: input.isDefault }) };
}
const FIELD_OF: Record<keyof RecipientErrors, AddressField> = { name: "recipientName", phone: "phone", provinceCode: "provinceCode", wardCode: "wardCode", streetAddress: "streetAddress" };
export function addressErrors(a: AddressInput, isWardOf?: (provinceCode: string, wardCode: string) => boolean): AddressErrors {
  const errors: AddressErrors = {};
  const r = recipientErrors({ name: a.recipientName, phone: a.phone, provinceCode: a.provinceCode, wardCode: a.wardCode, streetAddress: a.streetAddress }, isWardOf);
  for (const key of Object.keys(r) as (keyof RecipientErrors)[]) errors[FIELD_OF[key]] = true;
  if (a.label !== null && a.label.length > labelMax) errors.label = true;
  return errors;
}
/** The fields a VALIDATION_ERROR from Identity names ("body.phone"); a bad province/ward pair names the body. */
export function serverAddressErrors(error: unknown): AddressErrors {
  if (!(error instanceof ApiError) || error.code !== "VALIDATION_ERROR") return {};
  const fields = (error.details as { fields?: unknown } | undefined)?.fields;
  const errors: AddressErrors = {};
  if (!Array.isArray(fields)) return errors;
  for (const item of fields) {
    const path = String((item as { field?: unknown } | null)?.field ?? "");
    const match = /(?:^|\.)(label|recipientName|phone|provinceCode|wardCode|streetAddress)$/.exec(path);
    if (match) errors[match[1] as AddressField] = true;
    else if (path === "body" || path.endsWith(".body")) errors.wardCode = true;
  }
  return errors;
}

const json = { "Content-Type": "application/json" };
export const listAddresses = async (send: OrderRequester, signal?: AbortSignal) => parseAddressList(await send<unknown>("/users/me/addresses", { signal }));
export const addAddress = async (send: OrderRequester, body: AddressInput) => parseAddress(await send<unknown>("/users/me/addresses", { method: "POST", headers: json, body: JSON.stringify(body) }));
export const updateAddress = async (send: OrderRequester, id: string, patch: Partial<AddressInput>) => {
  if (!isUuid(id)) throw new Error("Invalid address");
  return parseAddress(await send<unknown>(`/users/me/addresses/${id}`, { method: "PATCH", headers: json, body: JSON.stringify(patch) }));
};
export const deleteAddress = async (send: OrderRequester, id: string) => {
  if (!isUuid(id)) throw new Error("Invalid address");
  await send<unknown>(`/users/me/addresses/${id}`, { method: "DELETE" });
};
