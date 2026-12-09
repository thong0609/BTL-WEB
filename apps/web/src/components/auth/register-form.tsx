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
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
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
      await auth.register(checked.value.email, checked.value.fullName, checked.value.password);
      // Registering does not sign anyone in (UC-ID-01): continue on the login page.
      const login = authPageUrl("/login", next);
      router.replace(login.includes("?") ? `${login}&registered=1` : `${login}?registered=1`);
      // On success `submitting` stays true and so does `inFlight`: the page is being replaced.
    } catch (error) {
      setFormError(describeAuthError(error, "register"));
      setSubmitting(false);
      inFlight.current = false;
    }
  }

  return (
    <AuthCard title="Đăng ký" subtitle="Tạo tài khoản khách hàng bằng email và mật khẩu.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField
          id="register-full-name"
          label="Họ và tên"
          autoComplete="name"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
          error={errors.fullName ? fieldErrorMessage(errors.fullName) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-email"
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          error={errors.email ? fieldErrorMessage(errors.email) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-password"
          label="Mật khẩu"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password ? fieldErrorMessage(errors.password) : undefined}
          disabled={submitting}
        />
        <TextField
          id="register-confirm-password"
          label="Nhập lại mật khẩu"
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          error={errors.confirmPassword ? fieldErrorMessage(errors.confirmPassword) : undefined}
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
          {submitting ? "Đang đăng ký..." : "Đăng ký"}
        </button>
      </form>
      <GoogleSignInButton disabled={submitting} />
      <p className="mt-6 text-sm text-neutral-600">
        Đã có tài khoản?{" "}
        <Link href={authPageUrl("/login", next)} className="font-semibold text-black underline">
          Đăng nhập
        </Link>
      </p>
    </AuthCard>
  );
}
