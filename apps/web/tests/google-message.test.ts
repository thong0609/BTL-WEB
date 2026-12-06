import assert from "node:assert/strict";
import { test } from "node:test";
import {
  GOOGLE_ERROR_CODES,
  isGoogleErrorCode,
  parseGoogleMessage,
  parseGoogleRedirect,
} from "../src/lib/auth/google-message";

const params = (query: string) => new URLSearchParams(query);

test("the exact success and error messages from the popup page are accepted", () => {
  assert.deepEqual(parseGoogleMessage({ type: "google-auth", status: "success" }), { status: "success" });
  for (const code of GOOGLE_ERROR_CODES) {
    assert.deepEqual(parseGoogleMessage({ type: "google-auth", status: "error", code }), { status: "error", code });
  }
});

test("a message with the wrong type, status or code is ignored", () => {
  assert.equal(parseGoogleMessage({ type: "other", status: "success" }), null);
  assert.equal(parseGoogleMessage({ status: "success" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "ok" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "SUCCESS" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error", code: "NOPE" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error", code: "google_auth_failed" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error", code: 7 }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error", code: null }), null);
});

test("success must not carry a code, and no message may carry extra fields", () => {
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "success", code: "GOOGLE_AUTH_FAILED" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "success", accessToken: "x" }), null);
  assert.equal(parseGoogleMessage({ type: "google-auth", status: "error", code: "GOOGLE_AUTH_FAILED", token: "x" }), null);
});

test("anything that is not a plain object is ignored", () => {
  for (const data of [null, undefined, "google-auth", 1, true, [], ["google-auth", "success"]]) {
    assert.equal(parseGoogleMessage(data), null);
  }
  class Fake {
    type = "google-auth";
    status = "success";
  }
  assert.equal(parseGoogleMessage(new Fake()), null);
  const bare = Object.create(null) as Record<string, unknown>;
  bare.type = "google-auth";
  bare.status = "success";
  assert.deepEqual(parseGoogleMessage(bare), { status: "success" });
});

test("inherited properties do not count as message fields", () => {
  const proto = { type: "google-auth", status: "success" };
  assert.equal(parseGoogleMessage(Object.create(proto)), null);
});

test("error codes are exactly the six in the contract", () => {
  assert.deepEqual([...GOOGLE_ERROR_CODES], [
    "ACCOUNT_LINK_REQUIRED",
    "GOOGLE_AUTH_FAILED",
    "GOOGLE_EMAIL_UNVERIFIED",
    "GOOGLE_EMAIL_MISMATCH",
    "GOOGLE_IDENTITY_TAKEN",
    "GOOGLE_ALREADY_LINKED",
  ]);
  assert.equal(isGoogleErrorCode("GOOGLE_AUTH_FAILED"), true);
  assert.equal(isGoogleErrorCode("REAUTH_FAILED"), false);
  assert.equal(isGoogleErrorCode(undefined), false);
});

test("redirect results are read from ?google= and ?code=", () => {
  assert.deepEqual(parseGoogleRedirect(params("google=success")), { status: "success" });
  assert.deepEqual(parseGoogleRedirect(params("google=error&code=GOOGLE_IDENTITY_TAKEN")), {
    status: "error",
    code: "GOOGLE_IDENTITY_TAKEN",
  });
  assert.deepEqual(parseGoogleRedirect(params("next=%2Fcart&google=success")), { status: "success" });
});

test("a redirect query that does not match the contract is ignored", () => {
  assert.equal(parseGoogleRedirect(params("")), null);
  assert.equal(parseGoogleRedirect(params("next=%2Fcart")), null);
  assert.equal(parseGoogleRedirect(params("google=error")), null);
  assert.equal(parseGoogleRedirect(params("google=error&code=NOPE")), null);
  assert.equal(parseGoogleRedirect(params("google=success&code=GOOGLE_AUTH_FAILED")), null);
  assert.equal(parseGoogleRedirect(params("google=maybe")), null);
  assert.equal(parseGoogleRedirect(params("google=Success")), null);
  assert.equal(parseGoogleRedirect(params("code=GOOGLE_AUTH_FAILED")), null);
});
