import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { GOOGLE_ERROR_CODES } from "../src/lib/auth/google-message";
import { describeLinkBeginError, describeOutcome, googleNoticeText } from "../src/lib/auth/google-errors";
import { describeAuthError } from "../src/lib/auth/forms";
import { MESSAGES } from "../src/i18n/messages";

const vi = MESSAGES.vi;
import { canLinkGoogle, googleIdentityOf, parseIdentities, validateLinkPassword } from "../src/lib/auth/identities";

const api = (status: number, code: string) => new ApiError("server text must never be shown", code, status);

test("the documented identities response is read as is", () => {
  assert.deepEqual(parseIdentities({ hasPassword: true, identities: [] }), { hasPassword: true, identities: [] });
  assert.deepEqual(
    parseIdentities({ hasPassword: false, identities: [{ provider: "GOOGLE", email: "a@gmail.com" }] }),
    { hasPassword: false, identities: [{ provider: "GOOGLE", email: "a@gmail.com" }] },
  );
  assert.deepEqual(
    parseIdentities({ hasPassword: true, identities: [{ provider: "GOOGLE", email: null }] }),
    { hasPassword: true, identities: [{ provider: "GOOGLE", email: null }] },
  );
});

test("a response that is not the documented shape is rejected, not guessed", () => {
  for (const raw of [
    null,
    undefined,
    "x",
    [],
    {},
    { identities: [] },
    { hasPassword: "true", identities: [] },
    { hasPassword: 1, identities: [] },
    { hasPassword: true },
    { hasPassword: true, identities: null },
    { hasPassword: true, identities: {} },
    { hasPassword: true, identities: ["GOOGLE"] },
    { hasPassword: true, identities: [null] },
    { hasPassword: true, identities: [[]] },
    { hasPassword: true, identities: [{ email: "a@gmail.com" }] },
    { hasPassword: true, identities: [{ provider: 1, email: null }] },
    { hasPassword: true, identities: [{ provider: "GOOGLE" }] },
    { hasPassword: true, identities: [{ provider: "GOOGLE", email: 5 }] },
  ]) {
    assert.equal(parseIdentities(raw), null, JSON.stringify(raw));
  }
});

test("a provider this screen does not know is dropped; malformed neighbours still fail the whole response", () => {
  assert.deepEqual(
    parseIdentities({ hasPassword: true, identities: [{ provider: "GITHUB", email: "a@x.io" }] }),
    { hasPassword: true, identities: [] },
  );
  assert.equal(parseIdentities({ hasPassword: true, identities: [{ provider: "GITHUB", email: 3 }] }), null);
});

test("Google can be linked only with a password and no Google identity yet", () => {
  const google = { provider: "GOOGLE", email: "a@gmail.com" } as const;
  assert.equal(canLinkGoogle({ hasPassword: true, identities: [] }), true);
  assert.equal(canLinkGoogle({ hasPassword: false, identities: [] }), false);
  assert.equal(canLinkGoogle({ hasPassword: true, identities: [google] }), false);
  assert.equal(canLinkGoogle({ hasPassword: false, identities: [google] }), false);
  assert.equal(googleIdentityOf({ hasPassword: true, identities: [google] }), google);
  assert.equal(googleIdentityOf({ hasPassword: true, identities: [] }), null);
});

test("the link password is checked by code points and never trimmed", () => {
  assert.equal(validateLinkPassword(""), "required");
  assert.equal(validateLinkPassword(" "), null);
  assert.equal(validateLinkPassword("x"), null);
  assert.equal(validateLinkPassword("a".repeat(128)), null);
  assert.equal(validateLinkPassword("a".repeat(129)), "too_long");
  assert.equal(validateLinkPassword("😀".repeat(128)), null);
  assert.equal(validateLinkPassword("😀".repeat(129)), "too_long");
});

test("each of the six Google error codes has its own sentence in each language", () => {
  for (const m of [MESSAGES.vi, MESSAGES.en]) {
  const seen = new Set<string>();
  for (const code of GOOGLE_ERROR_CODES) {
    const text = googleNoticeText(code, m);
    assert.ok(text.length > 10);
    assert.ok(!text.includes(code), "codes are never shown to the user");
    seen.add(text);
  }
  assert.equal(seen.size, GOOGLE_ERROR_CODES.length);
  }
  assert.match(googleNoticeText("ACCOUNT_LINK_REQUIRED", vi), /liên kết/);
  assert.match(googleNoticeText("GOOGLE_EMAIL_MISMATCH", vi), /trùng/);
});

test("outcomes map to a notice, and success maps to none", () => {
  assert.equal(describeOutcome({ status: "success" }), null);
  assert.equal(describeOutcome({ status: "error", code: "GOOGLE_AUTH_FAILED" }), "GOOGLE_AUTH_FAILED");
  assert.equal(describeOutcome({ status: "failed", reason: "cancelled" }), "cancelled");
  assert.equal(describeOutcome({ status: "failed", reason: "timeout" }), "timeout");
  assert.notEqual(googleNoticeText("cancelled", vi), googleNoticeText("timeout", vi));
  assert.match(googleNoticeText("blocked", vi), /cửa sổ bật lên/);
  assert.match(googleNoticeText("blocked", MESSAGES.en), /pop-ups/);
});

test("link/begin failures give a specific message and never the server text", () => {
  const wrong = describeLinkBeginError(api(403, "REAUTH_FAILED"), vi);
  assert.equal(wrong, "Mật khẩu không đúng.");
  const disabled = describeLinkBeginError(api(403, "FORBIDDEN"), vi);
  assert.notEqual(disabled, wrong);
  const expired = describeLinkBeginError(api(401, "AUTH_INVALID"), vi);
  const invalid = describeLinkBeginError(api(400, "VALIDATION_ERROR"), vi);
  const down = describeLinkBeginError(api(503, "DEPENDENCY_UNAVAILABLE"), vi);
  const network = describeLinkBeginError(api(0, "NETWORK_ERROR"), vi);
  const slow = describeLinkBeginError(api(0, "REQUEST_TIMEOUT"), vi);
  const other = describeLinkBeginError(api(500, "INTERNAL_ERROR"), vi);
  const unknown = describeLinkBeginError(new Error("boom"), vi);
  assert.equal(network, googleNoticeText("network", vi));
  assert.equal(slow, network);
  assert.equal(unknown, other);
  assert.equal(new Set([wrong, disabled, expired, invalid, down, network, other]).size, 7);
  for (const text of [wrong, disabled, expired, invalid, down, network, other]) {
    assert.ok(!text.includes("server text"));
  }
  // A 403 with another code is a refusal, not "wrong password".
  assert.equal(describeLinkBeginError(api(403, "SOMETHING"), vi), disabled);
});

test("link/begin 429 says how long to wait, like login and register, and never shows the server text", () => {
  const limited = (details?: unknown) => new ApiError("server text must never be shown", "RATE_LIMITED", 429, "req-1", details);
  assert.equal(describeLinkBeginError(limited({ retryAfterSeconds: 900 }), vi), "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 15 phút.");
  assert.equal(describeLinkBeginError(limited({ retryAfterSeconds: 61 }), MESSAGES.en), "Too many attempts. Please try again in 2 minutes.");
  assert.equal(describeLinkBeginError(limited({ retryAfterSeconds: 1 }), MESSAGES.en), "Too many attempts. Please try again in 1 minute.");
  for (const details of [undefined, null, {}, { retryAfterSeconds: "900" }, { retryAfterSeconds: 0 }, { retryAfterSeconds: 1.5 }]) {
    assert.equal(describeLinkBeginError(limited(details), vi), "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.");
  }
  // Identical to the sentence the forms give for the same answer.
  for (const details of [{ retryAfterSeconds: 900 }, undefined]) {
    assert.equal(describeLinkBeginError(limited(details), vi), describeAuthError(limited(details), "login", vi));
  }
  assert.doesNotMatch(describeLinkBeginError(limited({ retryAfterSeconds: 900 }), vi), /server text/);
  // Other statuses keep their own sentences.
  assert.equal(describeLinkBeginError(api(403, "REAUTH_FAILED"), vi), "Mật khẩu không đúng.");
});
