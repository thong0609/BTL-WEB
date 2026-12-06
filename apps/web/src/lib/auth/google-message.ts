// What the Google popup (or the redirect fallback) reports back, and nothing else. The popup page
// is served by Identity (HTTP-API.md 5A); this module accepts only that exact vocabulary and
// treats everything else as noise, because a message can come from any script on the same origin.

export const GOOGLE_MESSAGE_TYPE = "google-auth";
export const GOOGLE_CHANNEL_NAME = "commerce-google-auth";

export const GOOGLE_ERROR_CODES = [
  "ACCOUNT_LINK_REQUIRED",
  "GOOGLE_AUTH_FAILED",
  "GOOGLE_EMAIL_UNVERIFIED",
  "GOOGLE_EMAIL_MISMATCH",
  "GOOGLE_IDENTITY_TAKEN",
  "GOOGLE_ALREADY_LINKED",
] as const;

export type GoogleErrorCode = (typeof GOOGLE_ERROR_CODES)[number];
export type GoogleAuthResult = { status: "success" } | { status: "error"; code: GoogleErrorCode };

export function isGoogleErrorCode(value: unknown): value is GoogleErrorCode {
  return typeof value === "string" && (GOOGLE_ERROR_CODES as readonly string[]).includes(value);
}

function sameKeys(actual: string[], expected: string[]): boolean {
  return actual.length === expected.length && expected.every((key) => actual.includes(key));
}

/**
 * Reads one popup message. Returns null unless it is exactly `{type, status}` for success or
 * `{type, status, code}` for an error with a known code. No extra keys, no code on success.
 */
export function parseGoogleMessage(data: unknown): GoogleAuthResult | null {
  if (typeof data !== "object" || data === null || Array.isArray(data)) return null;
  const prototype = Object.getPrototypeOf(data);
  if (prototype !== Object.prototype && prototype !== null) return null;
  const record = data as Record<string, unknown>;
  if (record.type !== GOOGLE_MESSAGE_TYPE) return null;
  const keys = Object.keys(record);
  if (record.status === "success") {
    return sameKeys(keys, ["type", "status"]) ? { status: "success" } : null;
  }
  if (record.status === "error") {
    if (!sameKeys(keys, ["type", "status", "code"])) return null;
    return isGoogleErrorCode(record.code) ? { status: "error", code: record.code } : null;
  }
  return null;
}

/**
 * Reads `?google=success` or `?google=error&code=<CODE>` (display=redirect). The query string is
 * written by the server but travels through the address bar, so it is checked like any input.
 * Anything else, including `google=success` with a code, is ignored.
 */
export function parseGoogleRedirect(params: { get(name: string): string | null }): GoogleAuthResult | null {
  const status = params.get("google");
  const code = params.get("code");
  if (status === "success") return code === null ? { status: "success" } : null;
  if (status === "error") return isGoogleErrorCode(code) ? { status: "error", code } : null;
  return null;
}
