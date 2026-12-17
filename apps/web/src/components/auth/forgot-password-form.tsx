"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { AuthCard } from "./auth-card";
import { TextField } from "./text-field";
import { describeAuthError, fieldErrorMessage, validateForgot } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { requestPasswordReset } from "@/lib/auth/password-reset";
import { useLocale, useMessages } from "@/i18n/client";

export function ForgotPasswordForm() {
  const m = useMessages();
  const locale = useLocale();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<FieldErrorCode | null>(null);
  const [formError, setFormError] = useState<{ error: unknown } | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // Set synchronously, so a double click sends one request (and one email).
  const inFlight = useRef(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true;
    setFormError(null);
    const checked = validateForgot({ email });
    if (!checked.ok) {
      setError(checked.errors.email ?? null);
      inFlight.current = false;
      document.getElementById("forgot-email")?.focus();
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      // The same answer whether or not the email has an account: the page never says which.
      await requestPasswordReset(checked.value.email, locale);
      setSentTo(checked.value.email);
    } catch (failure) {
      setFormError({ error: failure });
    } finally {
      setSubmitting(false);
      inFlight.current = false;
    }
  }

  if (sentTo !== null) {
    return (
      <AuthCard title={m.auth.forgot.title}>
        <p role="status" className="alert-info">
          {m.auth.forgot.sent(sentTo)}
        </p>
        <div className="mt-6 flex flex-wrap gap-4 text-sm">
          <button type="button" className="text-link font-semibold" onClick={() => setSentTo(null)}>
            {m.auth.forgot.again}
          </button>
          <Link href="/login" className="text-link font-semibold">
            {m.auth.forgot.back}
          </Link>
        </div>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={m.auth.forgot.title} subtitle={m.auth.forgot.subtitle}>
      <form method="post" onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id="forgot-email"
          label={m.auth.email}
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={error ? fieldErrorMessage(error, m) : undefined}
          disabled={submitting}
        />
        {formError ? (
          <p role="alert" className="text-sm text-bad">
            {describeAuthError(formError.error, "forgot", m)}
          </p>
        ) : null}
        <button type="submit" disabled={submitting} className="btn-primary w-full">
          {submitting ? m.auth.forgot.submitting : m.auth.forgot.submit}
        </button>
      </form>
      <p className="mt-6 text-sm">
        <Link href="/login" className="text-link font-semibold">
          {m.auth.forgot.back}
        </Link>
      </p>
    </AuthCard>
  );
}
