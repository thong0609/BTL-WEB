import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { createSessionManager, type AuthUser, type Requester, type TokenResponse } from "../src/lib/auth/session";

// AuthProvider hands getState and subscribe straight to React's useSyncExternalStore. React then
// requires that getState returns the SAME object until something changed (otherwise it renders in
// a loop), and that every change notifies the subscribers. These tests pin that contract.

const user: AuthUser = { id: "11111111-1111-4111-8111-111111111111", email: "a@example.com", fullName: "An", role: "CUSTOMER", status: "ACTIVE", emailVerified: true };
const token: TokenResponse = { accessToken: "at1", expiresIn: 900, user };

function manager(handler: (path: string) => unknown) {
  const request: Requester = async <T>(path: string) => (await handler(path)) as T;
  return createSessionManager({ request, now: () => 1_000_000 });
}

test("getState returns the same object until the state changes", async () => {
  const m = manager((path) => (path === "/auth/login" ? token : undefined));
  const first = m.getState();
  assert.equal(m.getState(), first);
  assert.equal(m.getState(), first);
  await m.login("a@example.com", "secret-password");
  const second = m.getState();
  assert.notEqual(second, first);
  assert.equal(m.getState(), second);
});

test("subscribers are told about every change and can unsubscribe", async () => {
  const m = manager((path) => {
    if (path === "/auth/login") return token;
    if (path === "/auth/logout") return undefined;
    throw new ApiError("expired", "AUTH_INVALID", 401, "req-1");
  });
  let notified = 0;
  const unsubscribe = m.subscribe(() => {
    notified += 1;
  });
  await m.restore();
  assert.equal(m.getState().status, "anonymous");
  const afterRestore = notified;
  assert.ok(afterRestore >= 1);
  await m.login("a@example.com", "secret-password");
  assert.ok(notified > afterRestore);
  unsubscribe();
  const beforeLogout = notified;
  await m.logout();
  assert.equal(m.getState().status, "anonymous");
  assert.equal(notified, beforeLogout);
});

test("the state never contains the access token", async () => {
  const m = manager((path) => (path === "/auth/login" ? token : undefined));
  await m.login("a@example.com", "secret-password");
  assert.ok(!JSON.stringify(m.getState()).includes("at1"));
});
