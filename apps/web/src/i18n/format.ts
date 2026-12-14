import { INTL_LOCALE, type Locale } from "./config";

/**
 * VND in both languages; only the way the number is written changes ("1.234.567 ₫" / "₫1,234,567").
 * A string of digits is formatted as a BigInt, so amounts past 2^53 keep every digit.
 */
export function formatMoney(amount: string | number, locale: Locale): string {
  const format = new Intl.NumberFormat(INTL_LOCALE[locale], { style: "currency", currency: "VND" });
  if (typeof amount === "string" && /^[0-9]+$/.test(amount)) return format.format(BigInt(amount));
  const num = typeof amount === "string" ? Number.parseInt(amount, 10) : amount;
  return format.format(Number.isFinite(num) ? num : 0);
}

export function formatNumber(value: number, locale: Locale): string {
  return new Intl.NumberFormat(INTL_LOCALE[locale]).format(value);
}

export function formatDateTime(value: string | Date, locale: Locale): string {
  return new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeStyle: "short" }).format(
    typeof value === "string" ? new Date(value) : value,
  );
}

export function formatDate(value: string | Date, locale: Locale): string {
  return new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium" }).format(
    typeof value === "string" ? new Date(value) : value,
  );
}
