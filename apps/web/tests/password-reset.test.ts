import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { describeAuthError, validateForgot, validateNewPassword } from "../src/lib/auth/forms";
import { readResetToken, requestPasswordReset, resetPassword } from "../src/lib/auth/password-reset";
import { MESSAGES } from "../src/i18n/messages";

const vi = MESSAGES.vi;
const TOKEN = "A".repeat(20) + "_-" + "z".repeat(21);

test("the token is read from the fragment only when it has the issued shape", () => {
  assert.equal(readResetToken(`#token=${TOKEN}`), TOKEN);
  assert.equal(readResetToken(`token=${TOKEN}`), TOKEN);
  assert.equal(readResetToken(""), null);
  assert.equal(readResetToken("#token="), null);
  assert.equal(readResetToken(`#token=${TOKEN}x`), null);
  assert.equal(readResetToken(`#token=${TOKEN.slice(1)}!`), null);
  assert.equal(readResetToken("#other=1"), null);
});

test("forgot sends the email and the page language; reset sends token and password", async () => {
  const calls: Array<[string, RequestInit | undefined]> = [];
  const request = async <T,>(path: string, options?: RequestInit): Promise<T> => {
    calls.push([path, options]);
    return undefined as T;
  };
  await requestPasswordReset("a@b.co", "en", request);
  await resetPassword(TOKEN, "correct-horse", request);
  assert.deepEqual(
    calls.map(([path, options]) => [path, options?.method, JSON.parse(String(options?.body))]),
    [
      ["/auth/password/forgot", "POST", { email: "a@b.co", locale: "en" }],
      ["/auth/password/reset", "POST", { token: TOKEN, password: "correct-horse" }],
    ],
  );
});

test("forgot needs a plausible email and trims it", () => {
  assert.deepEqual(validateForgot({ email: " a@b.co " }), { ok: true, value: { email: "a@b.co" } });
  assert.deepEqual(validateForgot({ email: "" }), { ok: false, errors: { email: "required" } });
  assert.deepEqual(validateForgot({ email: "nope" }), { ok: false, errors: { email: "invalid_email" } });
});

test("a new password follows the registration rules and must be repeated", () => {
  assert.deepEqual(validateNewPassword({ password: "", confirmPassword: "" }), {
    ok: false,
    errors: { password: "required" },
  });
  assert.deepEqual(validateNewPassword({ password: "short", confirmPassword: "short" }), {
    ok: false,
    errors: { password: "too_short" },
  });
  assert.deepEqual(validateNewPassword({ password: "correct-horse", confirmPassword: "correct-hors" }), {
    ok: false,
    errors: { confirmPassword: "mismatch" },
  });
  assert.deepEqual(validateNewPassword({ password: " spaced pass ", confirmPassword: " spaced pass " }), {
    ok: true,
    value: { password: " spaced pass " },
  });
});

test("reset errors: a dead link, a rejected password, the limit and the network", () => {
  const dead = new ApiError("x", "RESET_LINK_INVALID", 400);
  assert.equal(describeAuthError(dead, "reset", vi), vi.auth.reset.linkInvalid);
  assert.equal(describeAuthError(new ApiError("x", "VALIDATION_ERROR", 400), "reset", vi), vi.auth.registerInvalid);
  assert.equal(describeAuthError(new ApiError("x", "NETWORK_ERROR", 0), "reset", vi), vi.errors.network);
  const limited = new ApiError("x", "RATE_LIMITED", 429, undefined, { retryAfterSeconds: 3000 });
  assert.equal(describeAuthError(limited, "forgot", vi), vi.auth.tooManyAttempts(50));
  assert.equal(describeAuthError(new ApiError("x", "VALIDATION_ERROR", 400), "forgot", vi), vi.auth.fields.invalid_email);
});
