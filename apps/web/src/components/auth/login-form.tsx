"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AuthCard } from "./auth-card";
import { GoogleSignInButton } from "./google-button";
import { TextField } from "./text-field";
import { describeAuthError, fieldErrorMessage, firstErrorField, validateLogin } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { googleNoticeText, type GoogleNotice } from "@/lib/auth/google-errors";
import { decideLoginLanding } from "@/lib/auth/google-flow";
import { parseGoogleRedirect } from "@/lib/auth/google-message";
import type { GoogleAuthResult } from "@/lib/auth/google-message";
import { authPageUrl, isSignedIn } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import { useMessages } from "@/i18n/client";

type Errors = Partial<Record<"email" | "password", FieldErrorCode>>;

const FIELD_ORDER = ["email", "password"] as const;
const FIELD_IDS = { email: "login-email", password: "login-password" } as const;

export function LoginForm() {
  const auth = useAuth();
  const m = useMessages();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const justRegistered = params.get("registered") === "1";
  const justReset = params.get("reset") === "1";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  // The failure itself, worded at render time so it follows a language switch.
  const [formError, setFormError] = useState<{ error: unknown } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // `submitting` is React state: it is still false when a second submit arrives in the same tick.
  // This ref is set synchronously, so only one request is ever in flight.
  const inFlight = useRef(false);

  // Google sends the browser back here with ?google=... when the popup was not used. Read it once;
  // it stays until the user starts another sign-in, so the redirect rule below cannot swallow it.
  const [landing, setLanding] = useState<GoogleAuthResult | null>(() => parseGoogleRedirect(params));
  const [landingNotice, setLandingNotice] = useState<GoogleNotice | null>(
    landing?.status === "error" ? landing.code : null,
  );
  const landingHandled = useRef(false);
  const { restore } = auth;
  useEffect(() => {
    if (landing === null || landingHandled.current) return;
    landingHandled.current = true;
    if (landing.status === "error") {
      // Take the result out of the address bar so a reload does not show it again.
      router.replace(authPageUrl("/login", next), { scroll: false });
      return;
    }
    // Success: the callback set the refresh cookie; fetch the session. The signed-in rule moves on.
    restore()
      .then((state) => {
        if (!isSignedIn(state)) setLandingNotice("no-session");
      })
      .catch(() => setLandingNotice("network"));
  }, [landing, next, restore, router]);
  function dismissLanding() {
    setLanding(null);
    setLandingNotice(null);
  }

  // After a successful login, or when a signed-in user opens this page, go on to the target.
  const decision = decideLoginLanding(auth.state, next, landing);
  const target = decision.kind === "redirect" ? decision.to : null;
  useEffect(() => {
    if (target !== null) router.replace(target);
  }, [target, router]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || inFlight.current) return;
    inFlight.current = true;
    setFormError(null);
    dismissLanding();
    const checked = validateLogin({ email, password });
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
      await auth.login(checked.value.email, checked.value.password);
      // On success `inFlight` stays true: the signed-in rule below redirects, and `submitting` is
      // reset in `finally`, so without it a second request could start before the redirect.
    } catch (error) {
      setFormError({ error });
      inFlight.current = false;
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard title={m.auth.login.title} subtitle={m.auth.login.subtitle}>
      {justRegistered ? (
        <p role="status" className="alert-info mb-4">
          {m.auth.login.registered}
        </p>
      ) : null}
      {justReset ? (
        <p role="status" className="alert-info mb-4">
          {m.auth.login.passwordReset}
        </p>
      ) : null}
      {landingNotice ? (
        <p role="alert" className="mb-4 text-sm text-bad">
          {googleNoticeText(landingNotice, m)}
        </p>
      ) : null}
      {auth.restoreFailed ? (
        <div role="alert" className="mb-4 text-sm text-bad">
          <p>{m.auth.login.restoreFailed}</p>
          <button
            type="button"
            onClick={auth.retryRestore}
            className="btn-secondary mt-2 py-2"
          >
            {m.auth.retry}
          </button>
        </div>
      ) : null}
      <form method="post" onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id="login-email"
          label={m.auth.email}
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email ? fieldErrorMessage(errors.email, m) : undefined}
          disabled={submitting}
        />
        <TextField
          id="login-password"
          label={m.auth.password}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password ? fieldErrorMessage(errors.password, m) : undefined}
          disabled={submitting}
        />
        <p className="-mt-2 text-right text-sm">
          <Link href="/forgot-password" className="text-link">
            {m.auth.login.forgot}
          </Link>
        </p>
        {formError ? (
          <p role="alert" className="text-sm text-bad">
            {describeAuthError(formError.error, "login", m)}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={submitting}
          className="btn-primary w-full"
        >
          {submitting ? m.auth.login.submitting : m.auth.login.submit}
        </button>
      </form>
      <GoogleSignInButton disabled={submitting} onStart={dismissLanding} />
      <p className="mt-6 text-sm text-ink-soft">
        {m.auth.login.noAccount}{" "}
        <Link href={authPageUrl("/register", next)} className="text-link font-semibold">
          {m.auth.login.register}
        </Link>
      </p>
    </AuthCard>
  );
}
