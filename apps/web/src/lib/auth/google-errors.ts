import type { Messages } from "@/i18n/messages";
import { ApiError } from "../api-client";
import { retryAfterMinutes } from "./forms";
import type { FlowOutcome } from "./google-flow";
import type { GoogleErrorCode } from "./google-message";

// Everything Google-related the user can be told. Server messages are never shown.

export type FlowFailure = "cancelled" | "timeout" | "blocked" | "network" | "no-session";
/** What to tell the user, as a key: the sentence is chosen when the page renders, in its language. */
export type GoogleNotice = GoogleErrorCode | FlowFailure;

export function googleNoticeText(notice: GoogleNotice, m: Messages): string {
  return m.auth.google[notice];
}

/** Failure of POST /auth/google/link/begin (password check before the Google popup opens). */
export function describeLinkBeginError(error: unknown, m: Messages): string {
  if (!(error instanceof ApiError)) return m.auth.link.generic;
  if (["NETWORK_ERROR", "REQUEST_TIMEOUT"].includes(error.code)) return m.auth.google.network;
  // Same sentence as login and register: the server's text is never shown.
  if (error.status === 429) {
    const minutes = retryAfterMinutes(error);
    return minutes === null ? m.auth.tooManyAttemptsLater : m.auth.tooManyAttempts(minutes);
  }
  if (error.status === 403 && error.code === "REAUTH_FAILED") return m.auth.link.wrongPassword;
  if (error.status === 403) return m.auth.link.forbidden;
  if (error.status === 401) return m.auth.link.expired;
  if (error.status === 400) return m.auth.link.invalidPassword;
  if (error.status === 503) return m.auth.link.unavailable;
  return m.auth.link.generic;
}

/**
 * What to tell the user about a finished popup flow. Null means success: nothing to report here,
 * the caller goes on to fetch the session or reload the identities.
 */
export function describeOutcome(outcome: FlowOutcome): GoogleNotice | null {
  if (outcome.status === "success") return null;
  if (outcome.status === "error") return outcome.code;
  return outcome.reason;
}
