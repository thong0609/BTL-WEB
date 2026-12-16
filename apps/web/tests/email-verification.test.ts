import assert from "node:assert/strict";
import { test } from "node:test";
import { needsVerification, readVerifyToken, resendVerification, verifyEmail } from "../src/lib/auth/email-verification";

const TOKEN = "a".repeat(43);

test("only a customer Identity calls unverified needs to verify", () => {
  assert.equal(needsVerification({ role: "CUSTOMER", emailVerified: false }), true);
  assert.equal(needsVerification({ role: "CUSTOMER", emailVerified: true }), false);
  assert.equal(needsVerification({ role: "ADMIN", emailVerified: false }), false);
  assert.equal(needsVerification({ role: "CUSTOMER" }), false);
  assert.equal(needsVerification(null), false);
});

test("the link token is read from the fragment, in the shape Identity issues", () => {
  assert.equal(readVerifyToken(`#token=${TOKEN}`), TOKEN);
  assert.equal(readVerifyToken("#token=short"), null);
  assert.equal(readVerifyToken(""), null);
});

test("verify and resend send what Identity expects", async () => {
  const calls: { path: string; body: unknown }[] = [];
  const request = async <T,>(path: string, init?: { body?: unknown }) => { calls.push({ path, body: JSON.parse(String(init?.body)) }); return undefined as T; };
  await verifyEmail(TOKEN, request);
  await resendVerification("en", request);
  assert.deepEqual(calls, [
    { path: "/auth/email/verify", body: { token: TOKEN } },
    { path: "/users/me/email-verification", body: { locale: "en" } },
  ]);
});
