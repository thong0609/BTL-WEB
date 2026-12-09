import { GOOGLE_CHANNEL_NAME, parseGoogleMessage } from "./google-message";
import type { GoogleAuthResult } from "./google-message";
import { decideGuestOnly } from "./guard";
import type { GuestDecision } from "./guard";
import type { SessionState } from "./session";

// One Google popup at a time. Everything that touches the browser is injected through FlowEnv,
// so the rules (who may speak, when to give up) are tested without a window.

export type PopupHandle = {
  /** The window object a "message" event reports as its `source` when this popup is the sender. */
  readonly source: unknown;
  readonly closed: boolean;
  navigate(url: string): void;
  close(): void;
};

export type MessageEventLike = { origin: string; source: unknown; data: unknown };

export type FlowEnv = {
  /** Open a window synchronously (it must run inside the click handler or browsers block it). */
  open(): PopupHandle | null;
  origin: string;
  /** window "message" events. Returns the function that removes the listener. */
  onMessage(handler: (event: MessageEventLike) => void): () => void;
  /** BroadcastChannel(name). Returns the function that closes the channel. */
  onChannel(name: string, handler: (data: unknown) => void): () => void;
  setTimeout(task: () => void, ms: number): unknown;
  clearTimeout(handle: unknown): void;
};

export type FlowOptions = {
  /** How often to look at popup.closed. */
  pollMs?: number;
  /** After the popup is seen closed, how long a late message may still arrive. */
  closedGraceMs?: number;
  /** Give up after this long even if the popup stays open (the OAuth cookie lives 10 minutes). */
  maxWaitMs?: number;
};

export const DEFAULT_POLL_MS = 500;
export const DEFAULT_CLOSED_GRACE_MS = 1_500;
export const DEFAULT_MAX_WAIT_MS = 10 * 60 * 1_000;

export type FlowOutcome = GoogleAuthResult | { status: "failed"; reason: "cancelled" | "timeout" };

export type FlowAttempt =
  | { kind: "busy" }
  | { kind: "blocked" }
  | {
      kind: "opened";
      /** Send the popup to the Google start URL (or any URL). */
      go(url: string): void;
      /** Stop waiting and close the popup, e.g. when link/begin failed. */
      abort(): void;
      result: Promise<FlowOutcome>;
    };

export type GoogleFlow = {
  open(): FlowAttempt;
  isActive(): boolean;
  /** Cancel whatever is pending and release listeners. Safe to call at any time. */
  dispose(): void;
};

export type GoogleStartOptions = { intent: "login" | "link"; display: "popup" | "redirect" };

export function googleStartUrl({ intent, display }: GoogleStartOptions): string {
  return `/api/v1/auth/google/start?intent=${intent}&display=${display}`;
}

export function createGoogleFlow(env: FlowEnv, options: FlowOptions = {}): GoogleFlow {
  const pollMs = options.pollMs ?? DEFAULT_POLL_MS;
  const closedGraceMs = options.closedGraceMs ?? DEFAULT_CLOSED_GRACE_MS;
  const maxWaitMs = options.maxWaitMs ?? DEFAULT_MAX_WAIT_MS;

  let finish: ((outcome: FlowOutcome) => void) | null = null;

  function open(): FlowAttempt {
    if (finish !== null) return { kind: "busy" };

    let popup: PopupHandle | null = null;
    let settled = false;
    let pollTimer: unknown;
    let graceTimer: unknown;
    let maxTimer: unknown = null;
    let removeMessage: () => void = () => undefined;
    let closeChannel: () => void = () => undefined;
    let resolve: (outcome: FlowOutcome) => void = () => undefined;
    const result = new Promise<FlowOutcome>((done) => {
      resolve = done;
    });

    function settle(outcome: FlowOutcome, closePopup: boolean) {
      if (settled) return; // the same result arrives through two channels; only the first counts
      settled = true;
      finish = null;
      env.clearTimeout(pollTimer);
      env.clearTimeout(graceTimer);
      env.clearTimeout(maxTimer);
      removeMessage();
      closeChannel();
      if (closePopup && popup !== null) {
        try {
          popup.close();
        } catch {
          // The window may already be gone.
        }
      }
      resolve(outcome);
    }

    // Listen BEFORE opening: the popup may answer quickly.
    removeMessage = env.onMessage((event) => {
      if (settled) return;
      if (event.origin !== env.origin) return;
      if (popup === null || event.source == null || event.source !== popup.source) return;
      const parsed = parseGoogleMessage(event.data);
      if (parsed !== null) settle(parsed, false);
    });
    closeChannel = env.onChannel(GOOGLE_CHANNEL_NAME, (data) => {
      if (settled) return;
      const parsed = parseGoogleMessage(data);
      if (parsed !== null) settle(parsed, false);
    });

    popup = env.open();
    if (popup === null) {
      settled = true;
      removeMessage();
      closeChannel();
      return { kind: "blocked" };
    }
    const opened = popup;

    finish = (outcome) => settle(outcome, true);
    maxTimer = env.setTimeout(() => settle({ status: "failed", reason: "timeout" }, true), maxWaitMs);

    function poll() {
      if (settled) return;
      if (opened.closed) {
        // Give a message that was posted just before the window closed a moment to arrive.
        graceTimer = env.setTimeout(() => settle({ status: "failed", reason: "cancelled" }, false), closedGraceMs);
        return;
      }
      pollTimer = env.setTimeout(poll, pollMs);
    }
    pollTimer = env.setTimeout(poll, pollMs);

    return {
      kind: "opened",
      go: (url) => {
        if (!settled) opened.navigate(url);
      },
      abort: () => settle({ status: "failed", reason: "cancelled" }, true),
      result,
    };
  }

  return {
    open,
    isActive: () => finish !== null,
    dispose: () => finish?.({ status: "failed", reason: "cancelled" }),
  };
}

/**
 * The login page after Google sent the browser back (display=redirect). A Google error is shown
 * and kept on screen even when a session exists, so a redirect cannot swallow the message;
 * success and plain visits follow the usual signed-in rule.
 */
export function decideLoginLanding(
  state: SessionState,
  next: string | null | undefined,
  landing: GoogleAuthResult | null,
): GuestDecision {
  if (landing !== null && landing.status === "error") return { kind: "stay" };
  return decideGuestOnly(state, next);
}
