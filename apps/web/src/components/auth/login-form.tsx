"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AuthCard } from "./auth-card";
import { TextField } from "./text-field";
import { describeAuthError, fieldErrorMessage, validateLogin } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { authPageUrl, decideGuestOnly } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";

type Errors = Partial<Record<"email" | "password", FieldErrorCode>>;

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

  // After a successful login, or when a signed-in user opens this page, go on to the target.
  const decision = decideGuestOnly(auth.state, next);
  const target = decision.kind === "redirect" ? decision.to : null;
  useEffect(() => {
    if (target !== null) router.replace(target);
  }, [target, router]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setFormError(null);
    const checked = validateLogin({ email, password });
    if (!checked.ok) {
      setErrors(checked.errors);
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      await auth.login(checked.value.email, checked.value.password);
    } catch (error) {
      setFormError(describeAuthError(error, "login"));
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
      {auth.restoreFailed ? (
        <p role="alert" className="mb-4 text-sm text-red-700">
          Không kiểm tra được phiên đăng nhập hiện tại. Bạn vẫn có thể đăng nhập bên dưới.
        </p>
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
      <p className="mt-6 text-sm text-neutral-600">
        Chưa có tài khoản?{" "}
        <Link href={authPageUrl("/register", next)} className="font-semibold text-black underline">
          Đăng ký
        </Link>
      </p>
    </AuthCard>
  );
}
