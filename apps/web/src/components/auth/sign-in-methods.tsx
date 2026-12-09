"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { TextField } from "./text-field";
import { fieldErrorMessage } from "@/lib/auth/forms";
import type { FieldErrorCode } from "@/lib/auth/forms";
import { browserFlowEnv } from "@/lib/auth/google-browser";
import { describeLinkBeginError, flowFailureMessage } from "@/lib/auth/google-errors";
import { createGoogleFlow, googleStartUrl } from "@/lib/auth/google-flow";
import type { GoogleFlow } from "@/lib/auth/google-flow";
import { settleLink } from "@/lib/auth/google-settle";
import { canLinkGoogle, googleIdentityOf, parseIdentities, validateLinkPassword } from "@/lib/auth/identities";
import type { IdentitiesView } from "@/lib/auth/identities";
import { useAuth } from "@/lib/auth/provider";

type Load = { status: "loading" } | { status: "failed" } | { status: "ready"; view: IdentitiesView };

const LABEL = "text-xs font-bold uppercase tracking-wider text-neutral-500";

/** "Phương thức đăng nhập" on the account page: what the account can sign in with, and linking Google. */
export function SignInMethods() {
  const { authorizedRequest } = useAuth();
  const flowRef = useRef<GoogleFlow | null>(null);
  const mounted = useRef(false);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [reloads, setReloads] = useState(0);
  const [asking, setAsking] = useState(false);
  const [password, setPassword] = useState("");
  const [fieldError, setFieldError] = useState<FieldErrorCode | null>(null);
  const [linking, setLinking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [linked, setLinked] = useState(false);

  useEffect(() => {
    mounted.current = true;
    const flow = createGoogleFlow(browserFlowEnv());
    flowRef.current = flow;
    return () => {
      mounted.current = false;
      flow.dispose();
      flowRef.current = null;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    authorizedRequest<unknown>("/users/me/identities")
      .then((raw) => {
        if (cancelled) return;
        const view = parseIdentities(raw);
        setLoad(view === null ? { status: "failed" } : { status: "ready", view });
      })
      .catch(() => {
        if (!cancelled) setLoad({ status: "failed" });
      });
    return () => {
      cancelled = true;
    };
  }, [authorizedRequest, reloads]);

  const reload = useCallback(() => {
    setLoad({ status: "loading" });
    setReloads((count) => count + 1);
  }, []);

  async function onLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const flow = flowRef.current;
    if (flow === null || linking) return;
    setError(null);
    setLinked(false);
    const invalid = validateLinkPassword(password);
    setFieldError(invalid);
    if (invalid !== null) return;

    // The popup must open inside this submit, before the password check below is awaited.
    const attempt = flow.open();
    if (attempt.kind === "busy") return;
    if (attempt.kind === "blocked") {
      setError(flowFailureMessage("blocked"));
      return;
    }
    setLinking(true);
    try {
      await authorizedRequest<void>("/auth/google/link/begin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
    } catch (failure) {
      attempt.abort();
      if (mounted.current) {
        setError(describeLinkBeginError(failure));
        setLinking(false);
      }
      return;
    }
    attempt.go(googleStartUrl({ intent: "link", display: "popup" }));
    const outcome = await attempt.result;
    // "Cancelled" is checked against the server before anything is shown, so a wrong notice never flashes.
    const settled = await settleLink(outcome, {
      loadIdentities: async () => parseIdentities(await authorizedRequest<unknown>("/users/me/identities")),
      isMounted: () => mounted.current,
    });
    if (settled === null) return;

    setPassword("");
    setLinking(false);
    if (settled.view !== null) setLoad({ status: "ready", view: settled.view });
    const { decision } = settled;
    if (decision.kind === "linked") {
      setAsking(false);
      setLinked(true);
      if (settled.view === null) reload();
      return;
    }
    if (decision.kind === "show-message" || decision.kind === "show-cancelled") setError(decision.message);
  }

  return (
    <section className="mt-6 border-t border-neutral-200 pt-6" aria-labelledby="sign-in-methods-title">
      <h2 id="sign-in-methods-title" className="text-sm font-bold">
        Phương thức đăng nhập
      </h2>
      {load.status === "loading" ? (
        <p role="status" className="mt-3 text-sm text-neutral-600">
          Đang tải...
        </p>
      ) : null}
      {load.status === "failed" ? (
        <div className="mt-3 text-sm">
          <p role="alert" className="text-red-700">
            Không tải được các phương thức đăng nhập.
          </p>
          <button type="button" onClick={reload} className="mt-2 underline font-semibold">
            Thử lại
          </button>
        </div>
      ) : null}
      {load.status === "ready" ? (
        <>
          <dl className="mt-3 space-y-3 text-sm">
            <div>
              <dt className={LABEL}>Mật khẩu</dt>
              <dd>{load.view.hasPassword ? "Đã đặt" : "Chưa đặt"}</dd>
            </div>
            <div>
              <dt className={LABEL}>Google</dt>
              <dd>{googleLine(load.view)}</dd>
            </div>
          </dl>
          {linked ? (
            <p role="status" className="mt-4 text-sm border border-black rounded px-3 py-2 bg-neutral-50">
              Đã liên kết tài khoản Google.
            </p>
          ) : null}
          {canLinkGoogle(load.view) ? (
            asking ? (
              <form onSubmit={onLink} noValidate className="mt-4 space-y-3">
                <TextField
                  id="link-password"
                  label="Nhập mật khẩu để liên kết Google"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  error={fieldError ? fieldErrorMessage(fieldError) : undefined}
                  disabled={linking}
                />
                {error ? (
                  <p role="alert" className="text-sm text-red-700">
                    {error}
                  </p>
                ) : null}
                <div className="flex gap-2">
                  <button
                    type="submit"
                    disabled={linking}
                    className="flex-1 py-2 px-4 bg-black text-white rounded text-sm font-semibold hover:bg-neutral-800 disabled:bg-neutral-500"
                  >
                    {linking ? "Đang chờ Google..." : "Tiếp tục với Google"}
                  </button>
                  <button
                    type="button"
                    disabled={linking}
                    onClick={() => {
                      setAsking(false);
                      setPassword("");
                      setFieldError(null);
                      setError(null);
                    }}
                    className="py-2 px-4 border border-black rounded text-sm font-semibold hover:bg-neutral-100 disabled:bg-neutral-100"
                  >
                    Hủy
                  </button>
                </div>
              </form>
            ) : (
              <>
                {error ? (
                  <p role="alert" className="mt-4 text-sm text-red-700">
                    {error}
                  </p>
                ) : null}
                <button
                  type="button"
                  onClick={() => {
                    setAsking(true);
                    setLinked(false);
                    setError(null);
                  }}
                  className="mt-4 w-full py-2 px-4 border border-black rounded text-sm font-semibold hover:bg-neutral-100"
                >
                  Liên kết Google
                </button>
              </>
            )
          ) : null}
        </>
      ) : null}
    </section>
  );
}

function googleLine(view: IdentitiesView): string {
  const google = googleIdentityOf(view);
  if (google === null) return "Chưa liên kết";
  return google.email === null ? "Đã liên kết" : `Đã liên kết (${google.email})`;
}
