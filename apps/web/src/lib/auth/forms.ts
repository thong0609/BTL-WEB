import type { Messages } from "@/i18n/messages";
import { ApiError } from "../api-client";

// Client-side checks for the login and register forms. They only save a round trip:
// the server stays the authority and applies its own rules again.

export const EMAIL_MAX_LENGTH = 254;
export const FULL_NAME_MAX_LENGTH = 150;
export const PASSWORD_MIN_LENGTH = 10;
export const PASSWORD_MAX_LENGTH = 128;

export type FieldErrorCode = "required" | "invalid_email" | "too_long" | "too_short" | "mismatch";

export type FormResult<Value, Field extends string> =
  | { ok: true; value: Value }
  | { ok: false; errors: Partial<Record<Field, FieldErrorCode>> };

export type LoginInput = { email: string; password: string };
export type RegisterInput = {
  fullName: string;
  email: string;
  password: string;
  confirmPassword: string;
};
export type RegisterValue = { fullName: string; email: string; password: string };
export type NewPasswordInput = { password: string; confirmPassword: string };

// Same rule as the server's JSON Schema maxLength/minLength: count code points, not UTF-16 units.
function length(text: string): number {
  return Array.from(text).length;
}

// Deliberately loose: one "@", no whitespace, a dot in the domain. Real validation is server-side.
const EMAIL_SHAPE = /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)+$/;

function checkEmail(raw: string): FieldErrorCode | null {
  const email = raw.trim();
  if (email === "") return "required";
  if (length(email) > EMAIL_MAX_LENGTH) return "too_long";
  if (!EMAIL_SHAPE.test(email)) return "invalid_email";
  return null;
}

// Passwords are never trimmed or altered: spaces at the ends are part of the password.
export function validateLogin(input: LoginInput): FormResult<LoginInput, "email" | "password"> {
  const errors: Partial<Record<"email" | "password", FieldErrorCode>> = {};
  const emailError = checkEmail(input.email);
  if (emailError) errors.email = emailError;
  // No length rules on login: they would leak the policy and reject older passwords.
  if (input.password === "") errors.password = "required";
  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return { ok: true, value: { email: input.email.trim(), password: input.password } };
}

export function validateForgot(input: { email: string }): FormResult<{ email: string }, "email"> {
  const emailError = checkEmail(input.email);
  if (emailError) return { ok: false, errors: { email: emailError } };
  return { ok: true, value: { email: input.email.trim() } };
}

function checkNewPassword(
  input: NewPasswordInput,
  errors: Partial<Record<"password" | "confirmPassword", FieldErrorCode>>,
): void {
  if (input.password === "") errors.password = "required";
  else if (length(input.password) < PASSWORD_MIN_LENGTH) errors.password = "too_short";
  else if (length(input.password) > PASSWORD_MAX_LENGTH) errors.password = "too_long";
  // Only compare once the password itself is acceptable, so one mistake shows one message.
  if (!errors.password && input.confirmPassword !== input.password) {
    errors.confirmPassword = "mismatch";
  }
}

export function validateNewPassword(
  input: NewPasswordInput,
): FormResult<{ password: string }, "password" | "confirmPassword"> {
  const errors: Partial<Record<"password" | "confirmPassword", FieldErrorCode>> = {};
  checkNewPassword(input, errors);
  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return { ok: true, value: { password: input.password } };
}

export function validateRegister(
  input: RegisterInput,
): FormResult<RegisterValue, "fullName" | "email" | "password" | "confirmPassword"> {
  const errors: Partial<
    Record<"fullName" | "email" | "password" | "confirmPassword", FieldErrorCode>
  > = {};

  const fullName = input.fullName.trim();
  if (fullName === "") errors.fullName = "required";
  else if (length(fullName) > FULL_NAME_MAX_LENGTH) errors.fullName = "too_long";

  const emailError = checkEmail(input.email);
  if (emailError) errors.email = emailError;

  checkNewPassword(input, errors);

  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return {
    ok: true,
    value: { fullName, email: input.email.trim(), password: input.password },
  };
}

// The first field with an error, in the order the fields appear on the page. The form moves
// keyboard focus there so a screen reader announces the problem and the user can start fixing it.
export function firstErrorField<Field extends string>(
  errors: Partial<Record<Field, FieldErrorCode>>,
  order: readonly Field[],
): Field | null {
  for (const field of order) {
    if (errors[field]) return field;
  }
  return null;
}

export function fieldErrorMessage(code: FieldErrorCode, m: Messages): string {
  return code === "too_short" ? m.auth.fields.too_short(PASSWORD_MIN_LENGTH) : m.auth.fields[code];
}

// Turns a failed auth request into one message for the form. It never shows the server's own
// message text, and for login it never says which part was wrong or whether the email exists.
/** Whole minutes to wait after a 429, from the server's `details.retryAfterSeconds`. */
export function retryAfterMinutes(error: ApiError): number | null {
  const details = error.details;
  if (!details || typeof details !== "object") return null;
  const seconds = (details as { retryAfterSeconds?: unknown }).retryAfterSeconds;
  if (typeof seconds !== "number" || !Number.isSafeInteger(seconds) || seconds < 1) return null;
  return Math.ceil(seconds / 60);
}

export function describeAuthError(
  error: unknown,
  action: "login" | "register" | "forgot" | "reset",
  m: Messages,
): string {
  if (!(error instanceof ApiError)) return m.errors.generic;
  if (["NETWORK_ERROR", "REQUEST_TIMEOUT"].includes(error.code) || error.status === 503) {
    return m.errors.network;
  }
  // The same answer whether or not the email has an account (the server counts both alike).
  if (error.status === 429) {
    const minutes = retryAfterMinutes(error);
    return minutes === null ? m.auth.tooManyAttemptsLater : m.auth.tooManyAttempts(minutes);
  }
  if (action === "login") {
    // The server answers 403 only after the password was correct (a wrong password is always 401),
    // so telling the user the account is locked reveals nothing to someone who does not hold it.
    if (error.status === 403) return m.auth.accountDisabled;
    if (error.status === 401 || error.status === 400) return m.auth.loginRejected;
    return m.errors.generic;
  }
  if (action === "forgot") return error.status === 400 ? m.auth.fields.invalid_email : m.errors.generic;
  if (action === "reset") {
    // Every dead link gets the same answer from the server; a too-short password is caught here first.
    if (error.code === "RESET_LINK_INVALID") return m.auth.reset.linkInvalid;
    if (error.status === 400) return m.auth.registerInvalid;
    return m.errors.generic;
  }
  if (error.status === 409) return m.auth.emailTaken;
  if (error.status === 400) return m.auth.registerInvalid;
  return m.errors.generic;
}
