import assert from "node:assert/strict";
import { test } from "node:test";
import {
  DEFAULT_CLOSED_GRACE_MS,
  DEFAULT_MAX_WAIT_MS,
  DEFAULT_POLL_MS,
  createGoogleFlow,
  decideLoginLanding,
  googleStartUrl,
} from "../src/lib/auth/google-flow";
import type { FlowAttempt, FlowEnv, FlowOutcome, MessageEventLike, PopupHandle } from "../src/lib/auth/google-flow";
import type { AuthUser, SessionState } from "../src/lib/auth/session";

const ORIGIN = "http://localhost:3100";
const OK = { type: "google-auth", status: "success" };
const FAIL = { type: "google-auth", status: "error", code: "GOOGLE_IDENTITY_TAKEN" };

class FakePopup implements PopupHandle {
  readonly source: unknown = this;
  closed = false;
  navigated: string[] = [];
  closeCalls = 0;
  navigate(url: string) {
    this.navigated.push(url);
  }
  close() {
    this.closeCalls += 1;
    this.closed = true;
  }
}

function makeEnv(options: { blocked?: boolean } = {}) {
  let clock = 0;
  let nextId = 1;
  const timers = new Map<number, { at: number; task: () => void }>();
  const messageHandlers = new Set<(event: MessageEventLike) => void>();
  const channelHandlers = new Set<(data: unknown) => void>();
  const everMessage: Array<(event: MessageEventLike) => void> = [];
  const everChannel: Array<(data: unknown) => void> = [];
  const popups: FakePopup[] = [];
  const channelNames: string[] = [];

  const env: FlowEnv = {
    open() {
      if (options.blocked) return null;
      const popup = new FakePopup();
      popups.push(popup);
      return popup;
    },
    origin: ORIGIN,
    onMessage(handler) {
      everMessage.push(handler);
      messageHandlers.add(handler);
      return () => messageHandlers.delete(handler);
    },
    onChannel(name, handler) {
      channelNames.push(name);
      everChannel.push(handler);
      channelHandlers.add(handler);
      return () => channelHandlers.delete(handler);
    },
    setTimeout(task, ms) {
      const id = nextId++;
      timers.set(id, { at: clock + ms, task });
      return id;
    },
    clearTimeout(handle) {
      timers.delete(handle as number);
    },
  };

  function advance(ms: number) {
    const target = clock + ms;
    for (;;) {
      let due: [number, { at: number; task: () => void }] | null = null;
      for (const entry of timers) if (entry[1].at <= target && (due === null || entry[1].at < due[1].at)) due = entry;
      if (due === null) break;
      timers.delete(due[0]);
      clock = Math.max(clock, due[1].at);
      due[1].task();
    }
    clock = target;
  }

  return {
    env,
    popups,
    channelNames,
    advance,
    pendingTimers: () => timers.size,
    listeners: () => messageHandlers.size + channelHandlers.size,
    message: (event: MessageEventLike) => [...messageHandlers].forEach((handler) => handler(event)),
    channel: (data: unknown) => [...channelHandlers].forEach((handler) => handler(data)),
    // Delivers to every handler ever registered, even one the flow already removed: a message that
    // was already queued in the browser when the flow ended.
    lateMessage: (event: MessageEventLike) => everMessage.forEach((handler) => handler(event)),
    lateChannel: (data: unknown) => everChannel.forEach((handler) => handler(data)),
  };
}

function opened(attempt: FlowAttempt) {
  assert.equal(attempt.kind, "opened");
  if (attempt.kind !== "opened") throw new Error("unreachable");
  return attempt;
}

// A promise that has not settled yet; used to prove a flow is still waiting.
async function pending(promise: Promise<FlowOutcome>): Promise<boolean> {
  const marker = Symbol("pending");
  return (await Promise.race([promise, Promise.resolve(marker)])) === marker;
}

test("start URLs carry the intent and display the contract defines", () => {
  assert.equal(googleStartUrl({ intent: "login", display: "popup" }), "/api/v1/auth/google/start?intent=login&display=popup");
  assert.equal(googleStartUrl({ intent: "login", display: "redirect" }), "/api/v1/auth/google/start?intent=login&display=redirect");
  assert.equal(googleStartUrl({ intent: "link", display: "popup" }), "/api/v1/auth/google/start?intent=link&display=popup");
});

test("a postMessage from our origin and from our popup settles the flow", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const attempt = opened(flow.open());
  attempt.go("/api/v1/auth/google/start?intent=login&display=popup");
  assert.deepEqual(t.popups[0].navigated, ["/api/v1/auth/google/start?intent=login&display=popup"]);
  assert.equal(flow.isActive(), true);
  t.message({ origin: ORIGIN, source: t.popups[0], data: OK });
  assert.deepEqual(await attempt.result, { status: "success" });
  assert.equal(flow.isActive(), false);
  assert.equal(t.popups[0].closeCalls, 0, "the popup closes itself");
});

test("an error message carries its code", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.message({ origin: ORIGIN, source: t.popups[0], data: FAIL });
  assert.deepEqual(await attempt.result, { status: "error", code: "GOOGLE_IDENTITY_TAKEN" });
});

test("a postMessage from another origin is ignored", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.message({ origin: "http://evil.example", source: t.popups[0], data: OK });
  t.message({ origin: "http://localhost:3101", source: t.popups[0], data: OK });
  t.message({ origin: "", source: t.popups[0], data: OK });
  assert.equal(await pending(attempt.result), true);
});

test("a postMessage from a window that is not our popup is ignored", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.message({ origin: ORIGIN, source: {}, data: OK });
  t.message({ origin: ORIGIN, source: null, data: OK });
  t.message({ origin: ORIGIN, source: undefined, data: OK });
  assert.equal(await pending(attempt.result), true);
});

test("a popup whose window is unknown never matches an event with no source", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow({
    ...t.env,
    open: () => ({ source: null, closed: false, navigate: () => undefined, close: () => undefined }),
  });
  const attempt = opened(flow.open());
  t.message({ origin: ORIGIN, source: null, data: OK });
  t.message({ origin: ORIGIN, source: undefined, data: OK });
  assert.equal(await pending(attempt.result), true);
});

test("malformed messages from the right place are ignored and do not end the flow", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  for (const data of [
    { type: "google-auth" },
    { type: "google-auth", status: "success", code: "GOOGLE_AUTH_FAILED" },
    { type: "google-auth", status: "error", code: "NOPE" },
    { type: "google-auth", status: "success", accessToken: "x" },
    "google-auth",
    null,
  ]) {
    t.message({ origin: ORIGIN, source: t.popups[0], data });
    t.channel(data);
  }
  assert.equal(await pending(attempt.result), true);
  t.channel(OK);
  assert.deepEqual(await attempt.result, { status: "success" });
});

test("the BroadcastChannel path works when the opener was lost", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  assert.deepEqual(t.channelNames, ["commerce-google-auth"]);
  t.channel(FAIL);
  assert.deepEqual(await attempt.result, { status: "error", code: "GOOGLE_IDENTITY_TAKEN" });
});

test("the same result arriving on both channels counts once", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const first = opened(flow.open());
  t.message({ origin: ORIGIN, source: t.popups[0], data: OK });
  t.channel(OK);
  t.channel(FAIL);
  t.message({ origin: ORIGIN, source: t.popups[0], data: FAIL });
  assert.deepEqual(await first.result, { status: "success" });
  // A second flow is not contaminated by the leftovers of the first.
  const second = opened(flow.open());
  assert.equal(await pending(second.result), true);
});

test("two quick messages: the first one wins and the second is dropped", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.channel(FAIL);
  t.channel(OK);
  assert.deepEqual(await attempt.result, { status: "error", code: "GOOGLE_IDENTITY_TAKEN" });
});

test("messages when no flow is waiting have no listener to reach", () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  assert.equal(t.listeners(), 0);
  t.message({ origin: ORIGIN, source: t.popups[0], data: OK });
  t.channel(OK);
  assert.equal(flow.isActive(), false);
  const attempt = opened(flow.open());
  assert.equal(t.listeners(), 2);
  t.channel(OK);
  assert.equal(t.listeners(), 0, "listeners are removed once the flow is settled");
  return attempt.result.then((outcome) => assert.deepEqual(outcome, { status: "success" }));
});

test("a message sent before the flow started does not settle a later flow", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  t.channel(OK); // nobody listening yet
  const attempt = opened(flow.open());
  assert.equal(await pending(attempt.result), true);
});

test("a second click while a flow is open does not open another window", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const first = opened(flow.open());
  assert.deepEqual(flow.open(), { kind: "busy" });
  assert.equal(t.popups.length, 1);
  t.channel(OK);
  await first.result;
  assert.equal(flow.open().kind, "opened");
  assert.equal(t.popups.length, 2);
});

test("a late abort of a finished attempt cannot touch the flow that replaced it", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const first = opened(flow.open());
  t.channel(OK);
  assert.deepEqual(await first.result, { status: "success" });
  const second = opened(flow.open());
  first.abort(); // e.g. a slow link/begin failure arriving after the popup already answered
  assert.equal(flow.isActive(), true);
  assert.deepEqual(flow.open(), { kind: "busy" });
  assert.equal(t.popups[0].closeCalls, 0, "the first popup is not closed a second time");
  assert.equal(await pending(second.result), true);
  t.channel(FAIL);
  assert.deepEqual(await second.result, { status: "error", code: "GOOGLE_IDENTITY_TAKEN" });
});

test("a blocked popup is reported and leaves nothing behind", () => {
  const t = makeEnv({ blocked: true });
  const flow = createGoogleFlow(t.env);
  assert.deepEqual(flow.open(), { kind: "blocked" });
  assert.equal(flow.isActive(), false);
  assert.equal(t.listeners(), 0);
  assert.equal(t.pendingTimers(), 0);
});

test("closing the popup without an answer cancels after the grace period", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.advance(DEFAULT_POLL_MS * 2);
  t.popups[0].closed = true;
  t.advance(DEFAULT_POLL_MS);
  assert.equal(await pending(attempt.result), true, "still inside the grace period");
  t.advance(DEFAULT_CLOSED_GRACE_MS - 1);
  assert.equal(await pending(attempt.result), true);
  t.advance(1);
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
  assert.equal(t.listeners(), 0);
  assert.equal(t.pendingTimers(), 0);
});

test("a message that arrives after the flow was cancelled is dropped", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const attempt = opened(flow.open());
  t.popups[0].closed = true;
  t.advance(DEFAULT_POLL_MS);
  t.advance(DEFAULT_CLOSED_GRACE_MS);
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
  t.lateMessage({ origin: ORIGIN, source: t.popups[0], data: OK });
  t.lateChannel(OK);
  t.lateChannel(FAIL);
  t.channel(OK);
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
  assert.equal(flow.isActive(), false);
  // The dropped message must not leak into the next flow either.
  const next = opened(flow.open());
  assert.equal(await pending(next.result), true);
});

test("an answer that arrives right after the window closed still counts", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.popups[0].closed = true;
  t.advance(DEFAULT_POLL_MS);
  t.channel(OK);
  assert.deepEqual(await attempt.result, { status: "success" });
  t.advance(DEFAULT_CLOSED_GRACE_MS * 2);
  assert.equal(t.pendingTimers(), 0);
});

test("an open popup is not cancelled while the user is still signing in", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.advance(DEFAULT_MAX_WAIT_MS - 1_000);
  assert.equal(await pending(attempt.result), true);
});

test("a popup left open past the wait limit times out and is closed", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env).open());
  t.advance(DEFAULT_MAX_WAIT_MS);
  assert.deepEqual(await attempt.result, { status: "failed", reason: "timeout" });
  assert.equal(t.popups[0].closeCalls, 1);
  assert.equal(t.pendingTimers(), 0);
});

test("abort closes the popup and reports a cancellation", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const attempt = opened(flow.open());
  attempt.abort();
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
  assert.equal(t.popups[0].closeCalls, 1);
  assert.equal(flow.isActive(), false);
  attempt.go("/late"); // too late: must not navigate a settled flow
  assert.deepEqual(t.popups[0].navigated, []);
});

test("dispose (unmount) cancels the flow, closes the popup and removes every listener", async () => {
  const t = makeEnv();
  const flow = createGoogleFlow(t.env);
  const attempt = opened(flow.open());
  flow.dispose();
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
  assert.equal(t.popups[0].closeCalls, 1);
  assert.equal(t.listeners(), 0);
  assert.equal(t.pendingTimers(), 0);
  flow.dispose(); // harmless when nothing is pending
});

test("custom timing options are honoured", async () => {
  const t = makeEnv();
  const attempt = opened(createGoogleFlow(t.env, { pollMs: 10, closedGraceMs: 20, maxWaitMs: 1_000 }).open());
  t.popups[0].closed = true;
  t.advance(10);
  t.advance(19);
  assert.equal(await pending(attempt.result), true);
  t.advance(1);
  assert.deepEqual(await attempt.result, { status: "failed", reason: "cancelled" });
});

const user: AuthUser = { id: "11111111-1111-4111-8111-111111111111", email: "a@example.com", fullName: "An", role: "CUSTOMER", status: "ACTIVE", emailVerified: true };
const signedIn: SessionState = { status: "authenticated", user };
const anonymous: SessionState = { status: "anonymous", user: null };
const unknown: SessionState = { status: "unknown", user: null };

test("a Google error on /login stays on screen even when a session exists", () => {
  const error = { status: "error", code: "GOOGLE_AUTH_FAILED" } as const;
  assert.deepEqual(decideLoginLanding(signedIn, "/cart", error), { kind: "stay" });
  assert.deepEqual(decideLoginLanding(anonymous, "/cart", error), { kind: "stay" });
  assert.deepEqual(decideLoginLanding(unknown, "/cart", error), { kind: "stay" });
});

test("a Google success on /login waits for the session, then goes to the home page", () => {
  const ok = { status: "success" } as const;
  assert.deepEqual(decideLoginLanding(unknown, null, ok), { kind: "loading" });
  assert.deepEqual(decideLoginLanding(signedIn, null, ok), { kind: "redirect", to: "/" });
  assert.deepEqual(decideLoginLanding(anonymous, null, ok), { kind: "stay" });
});

test("without a Google result /login behaves as before", () => {
  assert.deepEqual(decideLoginLanding(signedIn, "/cart", null), { kind: "redirect", to: "/cart" });
  assert.deepEqual(decideLoginLanding(anonymous, "/cart", null), { kind: "stay" });
  assert.deepEqual(decideLoginLanding(unknown, "/cart", null), { kind: "loading" });
});
