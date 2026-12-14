import { ApiError } from "@/lib/api-client";
import type { Messages } from "./messages";

/**
 * Text for a failure the browser detected on its own (no connection, timeout, bad JSON). Null for
 * an answer from the server: the caller words that one, because the server's text is not shown.
 */
export function clientErrorText(error: unknown, m: Messages): string | null {
  if (!(error instanceof ApiError)) return null;
  switch (error.code) {
    case "NETWORK_ERROR":
      return m.errors.network;
    case "REQUEST_TIMEOUT":
      return m.errors.timeout;
    case "REQUEST_ABORTED":
      return m.errors.aborted;
    case "INVALID_RESPONSE":
      return m.errors.invalidResponse;
    default:
      return null;
  }
}

/**
 * For admin pages: our own sentence in the page's language, followed by the server's detail when
 * there is one. Admins need that detail (which SKU clashed, which rule failed); customers never see it.
 */
export function adminErrorText(error: unknown, fallback: string, m: Messages): string {
  const client = clientErrorText(error, m);
  if (client) return client;
  return error instanceof ApiError && error.message ? `${fallback} ${m.errors.detail(error.message)}` : fallback;
}
