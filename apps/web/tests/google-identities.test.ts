import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { GOOGLE_ERROR_CODES } from "../src/lib/auth/google-message";
import { describeLinkBeginError, describeOutcome, flowFailureMessage, googleErrorMessage } from "../src/lib/auth/google-errors";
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

test("each of the six Google error codes has its own Vietnamese sentence", () => {
  const seen = new Set<string>();
  for (const code of GOOGLE_ERROR_CODES) {
    const text = googleErrorMessage(code);
    assert.ok(text.length > 10);
    assert.ok(!text.includes(code), "codes are never shown to the user");
    seen.add(text);
  }
  assert.equal(seen.size, GOOGLE_ERROR_CODES.length);
  assert.match(googleErrorMessage("ACCOUNT_LINK_REQUIRED"), /liên kết/);
  assert.match(googleErrorMessage("GOOGLE_EMAIL_MISMATCH"), /trùng/);
});

test("outcomes map to a message, and success maps to none", () => {
  assert.equal(describeOutcome({ status: "success" }), null);
  assert.equal(describeOutcome({ status: "error", code: "GOOGLE_AUTH_FAILED" }), googleErrorMessage("GOOGLE_AUTH_FAILED"));
  assert.equal(describeOutcome({ status: "failed", reason: "cancelled" }), flowFailureMessage("cancelled"));
  assert.equal(describeOutcome({ status: "failed", reason: "timeout" }), flowFailureMessage("timeout"));
  assert.notEqual(flowFailureMessage("cancelled"), flowFailureMessage("timeout"));
  assert.match(flowFailureMessage("blocked"), /cửa sổ bật lên/);
});

test("link/begin failures give a specific message and never the server text", () => {
  const wrong = describeLinkBeginError(api(403, "REAUTH_FAILED"));
  assert.equal(wrong, "Mật khẩu không đúng.");
  const disabled = describeLinkBeginError(api(403, "FORBIDDEN"));
  assert.notEqual(disabled, wrong);
  const expired = describeLinkBeginError(api(401, "AUTH_INVALID"));
  const invalid = describeLinkBeginError(api(400, "VALIDATION_ERROR"));
  const down = describeLinkBeginError(api(503, "DEPENDENCY_UNAVAILABLE"));
  const network = describeLinkBeginError(api(0, "NETWORK_ERROR"));
  const slow = describeLinkBeginError(api(0, "REQUEST_TIMEOUT"));
  const other = describeLinkBeginError(api(500, "INTERNAL_ERROR"));
  const unknown = describeLinkBeginError(new Error("boom"));
  assert.equal(network, flowFailureMessage("network"));
  assert.equal(slow, network);
  assert.equal(unknown, other);
  assert.equal(new Set([wrong, disabled, expired, invalid, down, network, other]).size, 7);
  for (const text of [wrong, disabled, expired, invalid, down, network, other]) {
    assert.ok(!text.includes("server text"));
  }
  // A 403 with another code is a refusal, not "wrong password".
  assert.equal(describeLinkBeginError(api(403, "SOMETHING")), disabled);
});
