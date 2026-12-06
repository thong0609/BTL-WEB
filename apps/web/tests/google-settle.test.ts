import assert from "node:assert/strict";
import { test } from "node:test";
import { flowFailureMessage, googleErrorMessage } from "../src/lib/auth/google-errors";
import type { FlowOutcome } from "../src/lib/auth/google-flow";
import { decidePopupResult, settleLink, settleLogin } from "../src/lib/auth/google-settle";
import type { IdentitiesView } from "../src/lib/auth/identities";
import type { AuthUser, SessionState } from "../src/lib/auth/session";

const user: AuthUser = { id: "11111111-1111-4111-8111-111111111111", email: "a@example.com", fullName: "An", role: "CUSTOMER", status: "ACTIVE" };
const signedIn: SessionState = { status: "authenticated", user };
const disabledUser: SessionState = { status: "authenticated", user: { ...user, status: "DISABLED" } };
const anonymous: SessionState = { status: "anonymous", user: null };

const SUCCESS: FlowOutcome = { status: "success" };
const CANCELLED: FlowOutcome = { status: "failed", reason: "cancelled" };
const TIMEOUT: FlowOutcome = { status: "failed", reason: "timeout" };
const GOOGLE_ERROR: FlowOutcome = { status: "error", code: "GOOGLE_IDENTITY_TAKEN" };

const linkedView: IdentitiesView = { hasPassword: true, identities: [{ provider: "GOOGLE", email: "a@gmail.com" }] };
const plainView: IdentitiesView = { hasPassword: true, identities: [] };

function loginDeps(result: SessionState | Error, mounted: () => boolean = () => true) {
  const calls = { restore: 0 };
  return {
    calls,
    deps: {
      restore: async () => {
        calls.restore += 1;
        if (result instanceof Error) throw result;
        return result;
      },
      isMounted: mounted,
    },
  };
}

function linkDeps(result: IdentitiesView | null | Error, mounted: () => boolean = () => true) {
  const calls = { load: 0 };
  return {
    calls,
    deps: {
      loadIdentities: async () => {
        calls.load += 1;
        if (result instanceof Error) throw result;
        return result;
      },
      isMounted: mounted,
    },
  };
}

const cancelledText = flowFailureMessage("cancelled");

test("pure rule: cancelled follows the server, and any doubt keeps the cancelled notice", () => {
  assert.deepEqual(decidePopupResult("login", CANCELLED, "yes"), { kind: "signed-in" });
  assert.deepEqual(decidePopupResult("login", CANCELLED, "no"), { kind: "show-cancelled", message: cancelledText });
  assert.deepEqual(decidePopupResult("login", CANCELLED, "error"), { kind: "show-cancelled", message: cancelledText });
  assert.deepEqual(decidePopupResult("login", CANCELLED, null), { kind: "show-cancelled", message: cancelledText });
  assert.deepEqual(decidePopupResult("link", CANCELLED, "yes"), { kind: "linked" });
  assert.deepEqual(decidePopupResult("link", CANCELLED, "no"), { kind: "show-cancelled", message: cancelledText });
  assert.deepEqual(decidePopupResult("link", CANCELLED, "error"), { kind: "show-cancelled", message: cancelledText });
  assert.deepEqual(decidePopupResult("link", CANCELLED, null), { kind: "show-cancelled", message: cancelledText });
});

test("pure rule: timeout and Google errors are never overridden by a server check", () => {
  for (const intent of ["login", "link"] as const) {
    for (const check of ["yes", "no", "error", null] as const) {
      assert.deepEqual(decidePopupResult(intent, TIMEOUT, check), { kind: "show-message", message: flowFailureMessage("timeout") });
      assert.deepEqual(decidePopupResult(intent, GOOGLE_ERROR, check), { kind: "show-message", message: googleErrorMessage("GOOGLE_IDENTITY_TAKEN") });
    }
  }
});

test("pure rule: success keeps the old behaviour", () => {
  assert.deepEqual(decidePopupResult("login", SUCCESS, "yes"), { kind: "signed-in" });
  assert.deepEqual(decidePopupResult("login", SUCCESS, "no"), { kind: "show-message", message: flowFailureMessage("no-session") });
  assert.deepEqual(decidePopupResult("login", SUCCESS, "error"), { kind: "show-message", message: flowFailureMessage("network") });
  assert.deepEqual(decidePopupResult("link", SUCCESS, null), { kind: "linked" });
});

test("login, cancelled, but the server has a session: signed in, no cancelled notice", async () => {
  const { deps, calls } = loginDeps(signedIn);
  assert.deepEqual(await settleLogin(CANCELLED, deps), { kind: "signed-in" });
  assert.equal(calls.restore, 1);
});

test("login, cancelled, no session: the cancelled notice", async () => {
  const { deps, calls } = loginDeps(anonymous);
  assert.deepEqual(await settleLogin(CANCELLED, deps), { kind: "show-cancelled", message: cancelledText });
  assert.equal(calls.restore, 1);
});

test("login, cancelled, a DISABLED user does not count as signed in", async () => {
  const { deps } = loginDeps(disabledUser);
  assert.deepEqual(await settleLogin(CANCELLED, deps), { kind: "show-cancelled", message: cancelledText });
});

test("login, cancelled, restore fails: the cancelled notice, not a network error", async () => {
  const { deps, calls } = loginDeps(new Error("network"));
  assert.deepEqual(await settleLogin(CANCELLED, deps), { kind: "show-cancelled", message: cancelledText });
  assert.equal(calls.restore, 1);
});

test("login: timeout and Google errors do not ask the server", async () => {
  for (const outcome of [TIMEOUT, GOOGLE_ERROR]) {
    const { deps, calls } = loginDeps(signedIn);
    const decision = await settleLogin(outcome, deps);
    assert.equal(decision?.kind, "show-message");
    assert.equal(calls.restore, 0);
  }
});

test("login, success: one restore, as before", async () => {
  const ok = loginDeps(signedIn);
  assert.deepEqual(await settleLogin(SUCCESS, ok.deps), { kind: "signed-in" });
  assert.equal(ok.calls.restore, 1);
  const none = loginDeps(anonymous);
  assert.deepEqual(await settleLogin(SUCCESS, none.deps), { kind: "show-message", message: flowFailureMessage("no-session") });
  const down = loginDeps(new Error("503"));
  assert.deepEqual(await settleLogin(SUCCESS, down.deps), { kind: "show-message", message: flowFailureMessage("network") });
});

test("login: a component that is already gone is left alone and the server is not asked", async () => {
  for (const outcome of [SUCCESS, CANCELLED, TIMEOUT, GOOGLE_ERROR]) {
    const { deps, calls } = loginDeps(signedIn, () => false);
    assert.equal(await settleLogin(outcome, deps), null);
    assert.equal(calls.restore, 0);
  }
});

test("login: a component that goes away while restore is running gets no decision", async () => {
  let mounted = true;
  const { deps, calls } = loginDeps(signedIn, () => mounted);
  const slow = { ...deps, restore: async () => { calls.restore += 1; mounted = false; return signedIn; } };
  assert.equal(await settleLogin(CANCELLED, slow), null);
  assert.equal(calls.restore, 1);
});

test("link, cancelled, Google is linked on the server: linked, no cancelled notice, fresh identities returned", async () => {
  const { deps, calls } = linkDeps(linkedView);
  const settled = await settleLink(CANCELLED, deps);
  assert.deepEqual(settled, { decision: { kind: "linked" }, view: linkedView });
  assert.equal(calls.load, 1);
});

test("link, cancelled, not linked: the cancelled notice, identities returned for the screen", async () => {
  const { deps, calls } = linkDeps(plainView);
  assert.deepEqual(await settleLink(CANCELLED, deps), {
    decision: { kind: "show-cancelled", message: cancelledText },
    view: plainView,
  });
  assert.equal(calls.load, 1);
});

test("link, cancelled, identities cannot be loaded (error or wrong shape): the cancelled notice", async () => {
  for (const result of [new Error("network"), null]) {
    const { deps, calls } = linkDeps(result);
    assert.deepEqual(await settleLink(CANCELLED, deps), {
      decision: { kind: "show-cancelled", message: cancelledText },
      view: null,
    });
    assert.equal(calls.load, 1);
  }
});

test("link: timeout and Google errors do not load identities", async () => {
  for (const outcome of [TIMEOUT, GOOGLE_ERROR]) {
    const { deps, calls } = linkDeps(linkedView);
    const settled = await settleLink(outcome, deps);
    assert.equal(settled?.decision.kind, "show-message");
    assert.equal(settled?.view, null);
    assert.equal(calls.load, 0);
  }
});

test("link, success: linked, and the caller reloads (no extra request here)", async () => {
  const { deps, calls } = linkDeps(plainView);
  assert.deepEqual(await settleLink(SUCCESS, deps), { decision: { kind: "linked" }, view: null });
  assert.equal(calls.load, 0);
});

test("link: a component that is already gone is left alone", async () => {
  for (const outcome of [SUCCESS, CANCELLED, TIMEOUT, GOOGLE_ERROR]) {
    const { deps, calls } = linkDeps(linkedView, () => false);
    assert.equal(await settleLink(outcome, deps), null);
    assert.equal(calls.load, 0);
  }
});

test("link: a component that goes away while identities load gets no decision", async () => {
  let mounted = true;
  const slow = { loadIdentities: async () => { mounted = false; return linkedView; }, isMounted: () => mounted };
  assert.equal(await settleLink(CANCELLED, slow), null);
});
