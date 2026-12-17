"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AuthCard } from "./auth-card";
import { TextField } from "./text-field";
import { describeAuthError, fieldErrorMessage, firstErrorField, validateNewPassword } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { readResetToken, resetPassword } from "@/lib/auth/password-reset";
import { useAuth } from "@/lib/auth/provider";
import { useMessages } from "@/i18n/client";

type Field = "password" | "confirmPassword";
const FIELD_ORDER = ["password", "confirmPassword"] as const;
const FIELD_IDS = { password: "reset-password", confirmPassword: "reset-confirm-password" } as const;

export function ResetPasswordForm() {
  const m = useMessages();
  const auth = useAuth();
  const router = useRouter();
  // undefined: not read yet (the fragment exists only in the browser); null: none in the address.
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errors, setErrors] = useState<Partial<Record<Field, FieldErrorCode>>>({});
  const [formError, setFormError] = useState<{ error: unknown } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const inFlight = useRef(false);
  const readOnce = useRef(false);

  useEffect(() => {
    // Read once, then take it out of the address bar and the history entry. The fragment exists
    // only in the browser, so it cannot be read during the server render or the first client one.
    // Guard with a ref so React StrictMode's second mount pass does not re-read an already-cleared hash.
    if (readOnce.current) return;
    readOnce.current = true;
    setToken(readResetToken(window.location.hash));
    if (window.location.hash) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || inFlight.current) return;
    inFlight.current = true;
    setFormError(null);
    const checked = validateNewPassword({ password, confirmPassword });
    if (!checked.ok) {
      setErrors(checked.errors);
      inFlight.current = false;
      const first = firstErrorField(checked.errors, FIELD_ORDER);
      if (first) document.getElementById(FIELD_IDS[first])?.focus();
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      await resetPassword(token, checked.value.password);
      // The server signed every session out, this browser's included: drop the local one too.
      await auth.logout().catch(() => undefined);
      router.replace("/login?reset=1");
      // On success `inFlight` stays true: the page is being replaced.
    } catch (failure) {
      setFormError({ error: failure });
      setSubmitting(false);
      inFlight.current = false;
    }
  }

  if (token === undefined) return null;
  if (token === null) {
    return (
      <AuthCard title={m.auth.reset.title}>
        <p role="alert" className="text-sm text-bad">
          {m.auth.reset.noToken}
        </p>
        <p className="mt-6 text-sm">
          <Link href="/forgot-password" className="text-link font-semibold">
            {m.auth.reset.requestNew}
          </Link>
        </p>
      </AuthCard>
    );
  }

  const linkDead = formError !== null && describeAuthError(formError.error, "reset", m) === m.auth.reset.linkInvalid;
  return (
    <AuthCard title={m.auth.reset.title} subtitle={m.auth.reset.subtitle}>
      <form method="post" onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id={FIELD_IDS.password}
          label={m.auth.reset.newPassword}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password ? fieldErrorMessage(errors.password, m) : undefined}
          disabled={submitting}
        />
        <TextField
          id={FIELD_IDS.confirmPassword}
          label={m.auth.reset.confirmPassword}
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          error={errors.confirmPassword ? fieldErrorMessage(errors.confirmPassword, m) : undefined}
          disabled={submitting}
        />
        {formError ? (
          <p role="alert" className="text-sm text-bad">
            {describeAuthError(formError.error, "reset", m)}
          </p>
        ) : null}
        <button type="submit" disabled={submitting} className="btn-primary w-full">
          {submitting ? m.auth.reset.submitting : m.auth.reset.submit}
        </button>
      </form>
      {linkDead ? (
        <p className="mt-6 text-sm">
          <Link href="/forgot-password" className="text-link font-semibold">
            {m.auth.reset.requestNew}
          </Link>
        </p>
      ) : null}
    </AuthCard>
  );
}
