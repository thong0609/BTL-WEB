import assert from "node:assert/strict";
import { test } from "node:test";
import { roleLabel, statusLabel } from "../src/lib/auth/account";
import { MESSAGES } from "../src/i18n/messages";

const vi = MESSAGES.vi;
import { authPageUrl, decideAccess, decideGuestOnly, isActiveUser, isSignedIn, loginUrl } from "../src/lib/auth/guard";
import type { AuthUser, SessionState } from "../src/lib/auth/session";

const customer: AuthUser = { id: "11111111-1111-4111-8111-111111111111", email: "a@example.com", fullName: "An", role: "CUSTOMER", status: "ACTIVE", emailVerified: true };
const admin: AuthUser = { ...customer, role: "ADMIN" };
const disabled: AuthUser = { ...customer, status: "DISABLED" };
const signedIn = (user: AuthUser): SessionState => ({ status: "authenticated", user });
const unknown: SessionState = { status: "unknown", user: null };
const anonymous: SessionState = { status: "anonymous", user: null };

test("only an authenticated ACTIVE user counts as signed in", () => {
  assert.equal(isSignedIn(signedIn(customer)), true);
  assert.equal(isSignedIn(signedIn(disabled)), false);
  assert.equal(isSignedIn(unknown), false);
  assert.equal(isSignedIn(anonymous), false);
  assert.equal(isSignedIn({ status: "authenticated", user: null }), false);
  assert.equal(isActiveUser(null), false);
  assert.equal(isActiveUser(disabled), false);
  assert.equal(isActiveUser(customer), true);
});

test("a page waits while the session is still being checked, and never redirects early", () => {
  assert.deepEqual(decideAccess(unknown, { path: "/account" }), { kind: "loading" });
  assert.deepEqual(decideGuestOnly(unknown, "/cart"), { kind: "loading" });
});

test("a signed-out visitor is sent to the login page and comes back afterwards", () => {
  assert.deepEqual(decideAccess(anonymous, { path: "/account" }), { kind: "redirect", to: "/login?next=%2Faccount" });
  assert.deepEqual(decideAccess(anonymous, { path: "/admin/products?page=2" }), { kind: "redirect", to: "/login?next=%2Fadmin%2Fproducts%3Fpage%3D2" });
});

test("a DISABLED user is treated as signed out", () => {
  assert.deepEqual(decideAccess(signedIn(disabled), { path: "/account" }), { kind: "redirect", to: "/login?next=%2Faccount" });
  assert.deepEqual(decideGuestOnly(signedIn(disabled), "/cart"), { kind: "stay" });
});

test("a role requirement refuses other roles without redirecting them", () => {
  assert.deepEqual(decideAccess(signedIn(customer), { path: "/admin", role: "ADMIN" }), { kind: "forbidden" });
  assert.deepEqual(decideAccess(signedIn(admin), { path: "/admin", role: "ADMIN" }), { kind: "allow" });
  assert.deepEqual(decideAccess(signedIn(customer), { path: "/account" }), { kind: "allow" });
  assert.deepEqual(decideAccess(anonymous, { path: "/admin", role: "ADMIN" }), { kind: "redirect", to: "/login?next=%2Fadmin" });
});

test("login and register pages send a signed-in user on, only to a safe local path", () => {
  assert.deepEqual(decideGuestOnly(signedIn(customer), "/cart"), { kind: "redirect", to: "/cart" });
  assert.deepEqual(decideGuestOnly(signedIn(customer), null), { kind: "redirect", to: "/" });
  assert.deepEqual(decideGuestOnly(signedIn(customer), "https://evil.example"), { kind: "redirect", to: "/" });
  assert.deepEqual(decideGuestOnly(signedIn(customer), "//evil.example"), { kind: "redirect", to: "/" });
  assert.deepEqual(decideGuestOnly(signedIn(customer), "/login"), { kind: "redirect", to: "/" });
  assert.deepEqual(decideGuestOnly(anonymous, "/cart"), { kind: "stay" });
});

test("auth page links keep a safe next path and drop an unsafe or pointless one", () => {
  assert.equal(authPageUrl("/login", "/checkout"), "/login?next=%2Fcheckout");
  assert.equal(authPageUrl("/register", "/checkout?x=1&y=2"), "/register?next=%2Fcheckout%3Fx%3D1%26y%3D2");
  assert.equal(authPageUrl("/login", "/"), "/login");
  assert.equal(authPageUrl("/login", null), "/login");
  assert.equal(authPageUrl("/login", undefined), "/login");
  assert.equal(authPageUrl("/login", "//evil.example"), "/login");
  assert.equal(authPageUrl("/register", "https://evil.example"), "/register");
  assert.equal(authPageUrl("/login", "/login"), "/login");
  assert.equal(authPageUrl("/login", "/register?next=/x"), "/login");
  assert.equal(loginUrl("/account"), "/login?next=%2Faccount");
  assert.equal(loginUrl("/"), "/login");
});

test("the next path survives a round trip through the URL", () => {
  const original = "/admin/products?q=a b&sort=price#top";
  const url = new URL(authPageUrl("/login", original), "http://localhost:3100");
  assert.equal(url.pathname, "/login");
  assert.equal(url.searchParams.get("next"), "/admin/products?q=a%20b&sort=price#top");
});

test("role and status labels are Vietnamese and never fail on an unexpected value", () => {
  assert.equal(roleLabel("CUSTOMER", vi), "Khách hàng");
  assert.equal(roleLabel("ADMIN", vi), "Quản trị viên");
  assert.equal(statusLabel("ACTIVE", vi), "Đang hoạt động");
  assert.equal(statusLabel("DISABLED", vi), "Đã bị khóa");
  assert.equal(roleLabel("OWNER" as AuthUser["role"], vi), "Không xác định");
  assert.equal(statusLabel("PENDING" as AuthUser["status"], vi), "Không xác định");
});
