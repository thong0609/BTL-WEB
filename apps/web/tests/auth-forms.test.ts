import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import {
  describeAuthError,
  fieldErrorMessage,
  firstErrorField,
  validateLogin,
  validateRegister,
  type FieldErrorCode,
} from "../src/lib/auth/forms";
import { MESSAGES } from "../src/i18n/messages";

const vi = MESSAGES.vi;
const en = MESSAGES.en;

const validRegister = {
  fullName: "Nguyễn Văn A",
  email: "user@example.com",
  password: "correct-horse",
  confirmPassword: "correct-horse",
};

test("login accepts a valid pair and trims only the email", () => {
  const result = validateLogin({ email: "  user@example.com ", password: " pass with spaces " });
  assert.deepEqual(result, {
    ok: true,
    value: { email: "user@example.com", password: " pass with spaces " },
  });
});

test("login reports an empty email and an empty password separately", () => {
  assert.deepEqual(validateLogin({ email: " ", password: "" }), {
    ok: false,
    errors: { email: "required", password: "required" },
  });
});

test("login does not apply password length rules", () => {
  assert.equal(validateLogin({ email: "a@b.co", password: "x" }).ok, true);
});

for (const [email, code] of [
  ["plain", "invalid_email"],
  ["a@b", "invalid_email"],
  ["a b@example.com", "invalid_email"],
  ["a@@example.com", "invalid_email"],
  ["a@example..com", "invalid_email"],
  ["@example.com", "invalid_email"],
  ["a@.com", "invalid_email"],
] as const) {
  test(`email shape rejects ${JSON.stringify(email)}`, () => {
    assert.deepEqual(validateLogin({ email, password: "x" }), {
      ok: false,
      errors: { email: code },
    });
  });
}

test("email length is limited to 254 and padding does not count", () => {
  const at254 = `${"a".repeat(254 - "@example.com".length)}@example.com`;
  assert.equal(validateLogin({ email: ` ${at254} `, password: "x" }).ok, true);
  const result = validateLogin({ email: `a${at254}`, password: "x" });
  assert.deepEqual(result, { ok: false, errors: { email: "too_long" } });
});

test("register returns trimmed name and email and the untouched password", () => {
  const result = validateRegister({
    ...validRegister,
    fullName: "  Nguyễn Văn A  ",
    email: " user@example.com ",
  });
  assert.deepEqual(result, {
    ok: true,
    value: { fullName: "Nguyễn Văn A", email: "user@example.com", password: "correct-horse" },
  });
});

test("register name must be 1 to 150 characters after trimming", () => {
  assert.deepEqual(validateRegister({ ...validRegister, fullName: "   " }), {
    ok: false,
    errors: { fullName: "required" },
  });
  assert.equal(validateRegister({ ...validRegister, fullName: "a".repeat(150) }).ok, true);
  assert.deepEqual(validateRegister({ ...validRegister, fullName: "a".repeat(151) }), {
    ok: false,
    errors: { fullName: "too_long" },
  });
});

test("register password must be 10 to 128 characters", () => {
  const nine = "a".repeat(9);
  assert.deepEqual(validateRegister({ ...validRegister, password: nine, confirmPassword: nine }), {
    ok: false,
    errors: { password: "too_short" },
  });
  const ten = "a".repeat(10);
  assert.equal(validateRegister({ ...validRegister, password: ten, confirmPassword: ten }).ok, true);
  const max = "a".repeat(128);
  assert.equal(validateRegister({ ...validRegister, password: max, confirmPassword: max }).ok, true);
  const over = "a".repeat(129);
  assert.deepEqual(
    validateRegister({ ...validRegister, password: over, confirmPassword: over }),
    { ok: false, errors: { password: "too_long" } },
  );
});

test("register counts code points, so an emoji is one character", () => {
  const nineAndEmoji = `${"a".repeat(9)}😀`;
  assert.equal(nineAndEmoji.length, 11);
  assert.equal(
    validateRegister({ ...validRegister, password: nineAndEmoji, confirmPassword: nineAndEmoji }).ok,
    true,
  );
  const eightAndEmoji = `${"a".repeat(8)}😀`;
  assert.deepEqual(
    validateRegister({ ...validRegister, password: eightAndEmoji, confirmPassword: eightAndEmoji }),
    { ok: false, errors: { password: "too_short" } },
  );
});

test("register password is not trimmed", () => {
  const password = "  spaced-pass  ";
  const result = validateRegister({ ...validRegister, password, confirmPassword: password });
  assert.deepEqual(result, {
    ok: true,
    value: { fullName: "Nguyễn Văn A", email: "user@example.com", password },
  });
});

test("register confirmation must match exactly", () => {
  assert.deepEqual(validateRegister({ ...validRegister, confirmPassword: "correct-horsE" }), {
    ok: false,
    errors: { confirmPassword: "mismatch" },
  });
  assert.deepEqual(validateRegister({ ...validRegister, confirmPassword: "" }), {
    ok: false,
    errors: { confirmPassword: "mismatch" },
  });
});

test("register shows no mismatch while the password itself is invalid", () => {
  assert.deepEqual(validateRegister({ ...validRegister, password: "short", confirmPassword: "x" }), {
    ok: false,
    errors: { password: "too_short" },
  });
});

test("register collects every field error at once", () => {
  assert.deepEqual(
    validateRegister({ fullName: "", email: "nope", password: "", confirmPassword: "" }),
    {
      ok: false,
      errors: { fullName: "required", email: "invalid_email", password: "required" },
    },
  );
});

test("every error code has a message in both languages", () => {
  const codes: FieldErrorCode[] = ["required", "invalid_email", "too_long", "too_short", "mismatch"];
  for (const code of codes) assert.notEqual(fieldErrorMessage(code, vi), fieldErrorMessage(code, en));
  assert.match(fieldErrorMessage("too_short", vi), /10/);
  assert.match(fieldErrorMessage("too_short", en), /10 characters/);
});

test("form errors follow the language", () => {
  assert.equal(describeAuthError(apiError(401), "login", en), "Wrong email or password.");
  assert.equal(describeAuthError(apiError(409), "register", en), "This email is already registered.");
});

const apiError = (status: number, code = "X", message = "server text") =>
  new ApiError(message, code, status, "req-1");

test("login treats 401 and 400 as the same generic message", () => {
  const messages = [401, 400].map((s) => describeAuthError(apiError(s), "login", vi));
  assert.equal(new Set(messages).size, 1);
  assert.equal(messages[0], "Email hoặc mật khẩu không đúng.");
});

test("login shows a locked-account message only for 403", () => {
  const locked = describeAuthError(apiError(403, "FORBIDDEN"), "login", vi);
  assert.equal(locked, "Tài khoản này đã bị khóa. Vui lòng liên hệ quản trị viên.");
  assert.notEqual(locked, describeAuthError(apiError(401), "login", vi));
  assert.notEqual(locked, describeAuthError(apiError(500), "login", vi));
  assert.doesNotMatch(describeAuthError(apiError(403), "login", vi), /server text/);
});

test("a 403 on register is not the locked-account message", () => {
  assert.doesNotMatch(describeAuthError(apiError(403), "register", vi), /khóa/);
});

test("firstErrorField follows the page order, not the object key order", () => {
  const order = ["fullName", "email", "password", "confirmPassword"] as const;
  assert.equal(firstErrorField({ confirmPassword: "mismatch", email: "invalid_email" }, order), "email");
  assert.equal(firstErrorField({ password: "too_short" }, order), "password");
  assert.equal(firstErrorField({ fullName: "required", confirmPassword: "mismatch" }, order), "fullName");
  assert.equal(firstErrorField({}, order), null);
});

test("firstErrorField on real validation output picks the topmost failing field", () => {
  const result = validateRegister({ ...validRegister, email: "nope", password: "short", confirmPassword: "x" });
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(firstErrorField(result.errors, ["fullName", "email", "password", "confirmPassword"]), "email");
  }
  const login = validateLogin({ email: "user@example.com", password: "" });
  assert.equal(login.ok, false);
  if (!login.ok) assert.equal(firstErrorField(login.errors, ["email", "password"]), "password");
});

test("register maps 409 to email taken and 400 to invalid fields", () => {
  assert.equal(describeAuthError(apiError(409), "register", vi), "Email này đã được đăng ký.");
  assert.match(describeAuthError(apiError(400), "register", vi), /chưa hợp lệ/);
});

test("conflict on login is a generic error, not an email-taken message", () => {
  assert.doesNotMatch(describeAuthError(apiError(409), "login", vi), /đã được đăng ký/);
});

test("unreachable server is reported the same for both forms", () => {
  for (const action of ["login", "register"] as const) {
    const expected = describeAuthError(apiError(503), action, vi);
    assert.match(expected, /kết nối/);
    assert.equal(describeAuthError(apiError(0, "NETWORK_ERROR"), action, vi), expected);
    assert.equal(describeAuthError(apiError(0, "REQUEST_TIMEOUT"), action, vi), expected);
  }
});

test("unknown errors give a generic message and never leak server text", () => {
  const generic = describeAuthError(new Error("boom"), "login", vi);
  assert.equal(describeAuthError("nope", "register", vi), generic);
  assert.equal(describeAuthError(apiError(500, "X", "stack trace here"), "login", vi), generic);
  assert.doesNotMatch(generic, /boom|stack/);
  assert.doesNotMatch(describeAuthError(apiError(409, "X", "secret detail"), "register", vi), /secret/);
});

test("429 asks to wait, in whole minutes rounded up, for login and register alike", () => {
  const limited = (details?: unknown) => new ApiError("Too many requests", "RATE_LIMITED", 429, "req-1", details);
  for (const action of ["login", "register"] as const) {
    assert.equal(describeAuthError(limited({ retryAfterSeconds: 900 }), action, vi), "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 15 phút.");
    assert.equal(describeAuthError(limited({ retryAfterSeconds: 61 }), action, en), "Too many attempts. Please try again in 2 minutes.");
    assert.equal(describeAuthError(limited({ retryAfterSeconds: 1 }), action, en), "Too many attempts. Please try again in 1 minute.");
  }
  for (const details of [undefined, null, {}, { retryAfterSeconds: "900" }, { retryAfterSeconds: 0 }, { retryAfterSeconds: 1.5 }]) {
    assert.equal(describeAuthError(limited(details), "login", vi), "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.");
  }
});
