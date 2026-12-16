import type { Locale } from "@/i18n/config";
import { apiRequest } from "../api-client";
import { readResetToken } from "./password-reset";

type Requester = <T>(path: string, options?: Parameters<typeof apiRequest>[1]) => Promise<T>;

/** Email verification (DEC-33). The link is /verify-email#token=…, like a reset link. */
export const readVerifyToken = readResetToken;

export function verifyEmail(token: string, request: Requester = apiRequest): Promise<void> {
  return request<void>("/auth/email/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
}

/** A new link for the signed-in account. 409 EMAIL_ALREADY_VERIFIED, 429 RATE_LIMITED. */
export function resendVerification(locale: Locale, request: Requester): Promise<void> {
  return request<void>("/users/me/email-verification", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ locale }),
  });
}

/** Unverified only when Identity says so. */
export function needsVerification(user: { role: string; emailVerified?: boolean } | null): boolean {
  return user !== null && user.role === "CUSTOMER" && user.emailVerified === false;
}
