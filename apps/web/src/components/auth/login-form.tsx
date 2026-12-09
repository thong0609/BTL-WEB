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
import { googleErrorMessage, flowFailureMessage } from "@/lib/auth/google-errors";
import { decideLoginLanding } from "@/lib/auth/google-flow";
import { parseGoogleRedirect } from "@/lib/auth/google-message";
import type { GoogleAuthResult } from "@/lib/auth/google-message";
import { authPageUrl, isSignedIn } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";

type Errors = Partial<Record<"email" | "password", FieldErrorCode>>;

const FIELD_ORDER = ["email", "password"] as const;
const FIELD_IDS = { email: "login-email", password: "login-password" } as const;

export function LoginForm() {
  const auth = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const justRegistered = params.get("registered") === "1";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // `submitting` is React state: it is still false when a second submit arrives in the same tick.
  // This ref is set synchronously, so only one request is ever in flight.
  const inFlight = useRef(false);

  // Google sends the browser back here with ?google=... when the popup was not used. Read it once;
  // it stays until the user starts another sign-in, so the redirect rule below cannot swallow it.
  const [landing, setLanding] = useState<GoogleAuthResult | null>(() => parseGoogleRedirect(params));
  const [landingNotice, setLandingNotice] = useState<string | null>(
    landing?.status === "error" ? googleErrorMessage(landing.code) : null,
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
        if (!isSignedIn(state)) setLandingNotice(flowFailureMessage("no-session"));
      })
      .catch(() => setLandingNotice(flowFailureMessage("network")));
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
      setFormError(describeAuthError(error, "login"));
      inFlight.current = false;
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard title="Đăng nhập" subtitle="Dùng email và mật khẩu của bạn để tiếp tục.">
      {justRegistered ? (
        <p role="status" className="mb-4 text-sm border border-black rounded px-3 py-2 bg-neutral-50">
          Đăng ký thành công. Hãy đăng nhập.
        </p>
      ) : null}
      {landingNotice ? (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {landingNotice}
        </p>
      ) : null}
      {auth.restoreFailed ? (
        <div role="alert" className="mb-4 text-sm text-red-700">
          <p>Không kiểm tra được phiên đăng nhập hiện tại. Bạn vẫn có thể đăng nhập bên dưới.</p>
          <button
            type="button"
            onClick={auth.retryRestore}
            className="mt-2 py-1 px-3 border border-black rounded text-sm font-semibold text-black hover:bg-neutral-100"
          >
            Thử lại
          </button>
        </div>
      ) : null}
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id="login-email"
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email ? fieldErrorMessage(errors.email) : undefined}
          disabled={submitting}
        />
        <TextField
          id="login-password"
          label="Mật khẩu"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password ? fieldErrorMessage(errors.password) : undefined}
          disabled={submitting}
        />
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={submitting}
          className="w-full py-2 px-4 bg-black text-white rounded text-sm font-semibold hover:bg-neutral-800 disabled:bg-neutral-500"
        >
          {submitting ? "Đang đăng nhập..." : "Đăng nhập"}
        </button>
      </form>
      <GoogleSignInButton disabled={submitting} onStart={dismissLanding} />
      <p className="mt-6 text-sm text-neutral-600">
        Chưa có tài khoản?{" "}
        <Link href={authPageUrl("/register", next)} className="font-semibold text-black underline">
          Đăng ký
        </Link>
      </p>
    </AuthCard>
  );
}
