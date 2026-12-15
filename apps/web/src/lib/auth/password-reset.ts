import type { Locale } from "@/i18n/config";
import { apiRequest } from "../api-client";

type Requester = <T>(path: string, options?: Parameters<typeof apiRequest>[1]) => Promise<T>;

// The server answers 202 whether or not the email has an account, so there is nothing to read.
export function requestPasswordReset(email: string, locale: Locale, request: Requester = apiRequest): Promise<void> {
  return request<void>("/auth/password/forgot", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, locale }),
  });
}

export function resetPassword(token: string, password: string, request: Requester = apiRequest): Promise<void> {
  return request<void>("/auth/password/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
}

// The email links to /reset-password#token=...: the fragment never leaves the browser, so the token
// is not in any server log or Referer header. Only the shape the server issues is accepted.
const TOKEN = /^[A-Za-z0-9_-]{43}$/;

export function readResetToken(hash: string): string | null {
  const params = new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash);
  const token = params.get("token");
  return token !== null && TOKEN.test(token) ? token : null;
}
