"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AuthCard } from "./auth-card";
import { useMessages } from "@/i18n/client";
import { ApiError } from "@/lib/api-client";
import { readVerifyToken, verifyEmail } from "@/lib/auth/email-verification";
import { useAuth } from "@/lib/auth/provider";

type Phase = "reading" | "noToken" | "checking" | "done" | "invalid" | "failed";

/** Opens from the link in the verification email: /verify-email#token=… (DEC-33). */
export function VerifyEmailView() {
  const m = useMessages();
  const t = m.verifyEmail;
  const { restore, state } = useAuth();
  const [phase, setPhase] = useState<Phase>("reading");
  const token = useRef<string | null>(null);

  const run = useCallback(async () => {
    if (!token.current) return;
    setPhase("checking");
    try {
      await verifyEmail(token.current);
      setPhase("done");
      // A signed-in tab learns the new state now rather than at the next token refresh.
      restore().catch(() => undefined);
    } catch (e) {
      setPhase(e instanceof ApiError && e.code === "VERIFY_LINK_INVALID" ? "invalid" : "failed");
    }
  }, [restore]);

  useEffect(() => {
    // The fragment exists only in the browser: read it once after mount, then drop it from the
    // address bar and the history entry.
    token.current = readVerifyToken(window.location.hash);
    if (window.location.hash) window.history.replaceState(null, "", window.location.pathname + window.location.search);
    if (!token.current) { setPhase("noToken"); return; }
    void run();
  }, [run]);

  if (phase === "reading") return null;
  const signedIn = state.status === "authenticated";
  return <AuthCard title={t.title}>
    {phase === "checking" && <p role="status" className="text-sm">{t.checking}</p>}
    {phase === "done" && <p role="status" className="text-sm text-ok">{t.done}</p>}
    {(phase === "invalid" || phase === "noToken" || phase === "failed") && <p role="alert" className="text-sm text-bad">{t[phase]}</p>}
    {phase === "failed" && <button type="button" className="btn-secondary mt-4" onClick={() => void run()}>{t.retry}</button>}
    {phase !== "checking" && <p className="mt-6 flex flex-wrap gap-4 text-sm">
      <Link href="/products" className="text-link font-semibold">{t.toShop}</Link>
      <Link href={signedIn ? "/account" : "/login"} className="text-link">{signedIn ? t.toAccount : m.auth.login.title}</Link>
    </p>}
  </AuthCard>;
}
