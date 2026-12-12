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
