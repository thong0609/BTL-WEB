import { flowFailureMessage, googleErrorMessage } from "./google-errors";
import type { FlowOutcome } from "./google-flow";
import { isSignedIn } from "./guard";
import { googleIdentityOf } from "./identities";
import type { IdentitiesView } from "./identities";
import type { SessionState } from "./session";

// What to do once the Google popup is over. A popup that is reported "cancelled" may not have been
// cancelled at all: if Google cut window.opener (COOP), the window looks closed while the user is
// still signing in, and the server may well have finished the job. The message rules in
// google-flow.ts stay strict; the answer to "did it work?" comes from the server instead.

/** What the server says: "yes" = signed in (login) or Google linked (link); "error" = could not ask. */
export type ServerCheck = "yes" | "no" | "error";
export type PopupIntent = "login" | "link";

export type PopupDecision =
  | { kind: "signed-in" }
  | { kind: "linked" }
  | { kind: "show-cancelled"; message: string }
  | { kind: "show-message"; message: string };

function isCancelled(outcome: FlowOutcome): boolean {
  return outcome.status === "failed" && outcome.reason === "cancelled";
}

/** Pure rule. `check` is only meaningful for the outcomes that ask the server (see settleLogin/settleLink). */
export function decidePopupResult(intent: PopupIntent, outcome: FlowOutcome, check: ServerCheck | null): PopupDecision {
  if (outcome.status === "error") return { kind: "show-message", message: googleErrorMessage(outcome.code) };
  if (outcome.status === "failed" && outcome.reason === "timeout") {
    return { kind: "show-message", message: flowFailureMessage("timeout") };
  }
  if (outcome.status === "success") {
    if (intent === "link") return { kind: "linked" };
    if (check === "yes") return { kind: "signed-in" };
    return {
      kind: "show-message",
      message: flowFailureMessage(check === "error" ? "network" : "no-session"),
    };
  }
  // Cancelled: believe the server over the popup. Any doubt falls back to "you closed the window".
  if (check === "yes") return intent === "link" ? { kind: "linked" } : { kind: "signed-in" };
  return { kind: "show-cancelled", message: flowFailureMessage("cancelled") };
}

export type LoginSettleDeps = {
  /** session.restore(): POST /auth/refresh. May reject on network/5xx. */
  restore: () => Promise<SessionState>;
  isMounted: () => boolean;
};

/** Login popup finished. Null means the component is gone: do nothing. restore() runs at most once. */
export async function settleLogin(outcome: FlowOutcome, deps: LoginSettleDeps): Promise<PopupDecision | null> {
  if (!deps.isMounted()) return null;
  let check: ServerCheck | null = null;
  if (outcome.status === "success" || isCancelled(outcome)) {
    try {
      check = isSignedIn(await deps.restore()) ? "yes" : "no";
    } catch {
      check = "error";
    }
    if (!deps.isMounted()) return null;
  }
  return decidePopupResult("login", outcome, check);
}

export type LinkSettleDeps = {
  /** GET /users/me/identities, already parsed; null when the response is not the documented shape. */
  loadIdentities: () => Promise<IdentitiesView | null>;
  isMounted: () => boolean;
};

export type LinkSettled = {
  decision: PopupDecision;
  /** Fresh identities when they were fetched here, so the screen can show them without a second request. */
  view: IdentitiesView | null;
};

/** Link popup finished. Identities are fetched here only for "cancelled". Null means the component is gone. */
export async function settleLink(outcome: FlowOutcome, deps: LinkSettleDeps): Promise<LinkSettled | null> {
  if (!deps.isMounted()) return null;
  let check: ServerCheck | null = null;
  let view: IdentitiesView | null = null;
  if (isCancelled(outcome)) {
    try {
      view = await deps.loadIdentities();
    } catch {
      view = null;
    }
    if (!deps.isMounted()) return null;
    check = view === null ? "error" : googleIdentityOf(view) !== null ? "yes" : "no";
  }
  return { decision: decidePopupResult("link", outcome, check), view };
}
