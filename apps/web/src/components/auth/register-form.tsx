"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AuthCard } from "./auth-card";
import { GoogleSignInButton } from "./google-button";
import { TextField } from "./text-field";
import { describeAuthError, fieldErrorMessage, firstErrorField, validateRegister } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { authPageUrl, decideGuestOnly } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import { useLocale, useMessages } from "@/i18n/client";
import { POLICY_VERSION } from "@/i18n/messages/policies";

type Field = "fullName" | "email" | "password" | "confirmPassword";
type Errors = Partial<Record<Field, FieldErrorCode>>;

const FIELD_ORDER = ["fullName", "email", "password", "confirmPassword"] as const;
const FIELD_IDS = {
  fullName: "register-full-name",
  email: "register-email",
  password: "register-password",
  confirmPassword: "register-confirm-password",
} as const;

export function RegisterForm() {
  const auth = useAuth();
  const m = useMessages();
  const locale = useLocale();
  const c = m.auth.register.consent;
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  // Consent to the policies (DEC-35): required, never ticked in advance.
  const [agreed, setAgreed] = useState(false);
  const [consentMissing, setConsentMissing] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<{ error: unknown } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // `submitting` is React state: it is still false when a second submit arrives in the same tick.
  // This ref is set synchronously, so only one request is ever in flight.
  const inFlight = useRef(false);

  // A signed-in user has no reason to register again.
  const decision = decideGuestOnly(auth.state, next);
  const target = decision.kind === "redirect" ? decision.to : null;
  useEffect(() => {
    if (target !== null) router.replace(target);
  }, [target, router]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || inFlight.current) return;
    inFlight.current = true;
    setFormError(null);
    const checked = validateRegister({ fullName, email, password, confirmPassword });
    setConsentMissing(!agreed);
    if (!checked.ok) {
      setErrors(checked.errors);
      inFlight.current = false;
      const first = firstErrorField(checked.errors, FIELD_ORDER);
      if (first) document.getElementById(FIELD_IDS[first])?.focus();
      return;
    }
    setErrors({});
    if (!agreed) {
      inFlight.current = false;
      document.getElementById("register-consent")?.focus();
      return;
    }
    setSubmitting(true);
    try {
      await auth.register(checked.value.email, checked.value.fullName, checked.value.password, locale, POLICY_VERSION);
      // Registering does not sign anyone in (UC-ID-01): continue on the login page.
      const login = authPageUrl("/login", next);
      router.replace(login.includes("?") ? `${login}&registered=1` : `${login}?registered=1`);
      // On success `submitting` stays true and so does `inFlight`: the page is being replaced.
    } catch (error) {
      setFormError({ error });
      setSubmitting(false);
      inFlight.current = false;
    }
  }

  return (
    <AuthCard title={m.auth.register.title} subtitle={m.auth.register.subtitle}>
      <form method="post" onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id="register-full-name"
          label={m.auth.fullName}
          autoComplete="name"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
          error={errors.fullName ? fieldErrorMessage(errors.fullName, m) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-email"
          label={m.auth.email}
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email ? fieldErrorMessage(errors.email, m) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-password"
          label={m.auth.password}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password ? fieldErrorMessage(errors.password, m) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-confirm-password"
          label={m.auth.register.confirmPassword}
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          error={errors.confirmPassword ? fieldErrorMessage(errors.confirmPassword, m) : undefined}
          disabled={submitting}
        />
        <div>
          <label className="flex items-start gap-3 text-sm leading-6">
            <input
              id="register-consent"
              type="checkbox"
              className="mt-1 size-4 shrink-0"
              checked={agreed}
              onChange={(event) => { setAgreed(event.target.checked); if (event.target.checked) setConsentMissing(false); }}
              disabled={submitting}
              aria-invalid={consentMissing || undefined}
              aria-describedby={consentMissing ? "register-consent-error" : undefined}
            />
            <span>
              {c.before}<Link href="/policies/terms" target="_blank" className="text-link">{c.terms}</Link>{c.and}<Link href="/policies/privacy" target="_blank" className="text-link">{c.privacy}</Link>{c.after}
            </span>
          </label>
          {consentMissing ? <p id="register-consent-error" className="mt-1 text-sm text-bad">{c.required}</p> : null}
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-bad">
            {describeAuthError(formError.error, "register", m)}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={submitting}
          className="btn-primary w-full"
        >
          {submitting ? m.auth.register.submitting : m.auth.register.submit}
        </button>
      </form>
      <GoogleSignInButton disabled={submitting} />
      <p className="mt-3 text-xs text-muted">{c.google}</p>
      <p className="mt-6 text-sm text-ink-soft">
        {m.auth.register.haveAccount}{" "}
        <Link href={authPageUrl("/login", next)} className="text-link font-semibold">
          {m.auth.register.login}
        </Link>
      </p>
    </AuthCard>
  );
}
