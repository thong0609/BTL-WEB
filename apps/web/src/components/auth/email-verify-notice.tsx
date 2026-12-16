"use client";

import { useState } from "react";
import { useLocale, useMessages } from "@/i18n/client";
import { ApiError } from "@/lib/api-client";
import type { OrderRequester } from "@/lib/orders";
import { needsVerification, resendVerification } from "@/lib/auth/email-verification";
import type { AuthUser } from "@/lib/auth/session";

type Outcome = "sent" | "already" | "limited" | "failed";

/** Shown to a customer whose email is not verified yet (DEC-33), with a way to get a new link. */
export function EmailVerifyNotice({ user, request, className = "" }: { user: AuthUser | null; request: OrderRequester; className?: string }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.verifyEmail.notice;
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  if (!user || !needsVerification(user)) return null;

  async function resend() {
    setBusy(true); setOutcome(null);
    try { await resendVerification(locale, request); setOutcome("sent"); }
    catch (e) {
      setOutcome(e instanceof ApiError && e.code === "EMAIL_ALREADY_VERIFIED" ? "already" : e instanceof ApiError && e.status === 429 ? "limited" : "failed");
    } finally { setBusy(false); }
  }

  return <section className={`alert-info ${className}`} aria-labelledby="verify-notice-title">
    <h2 id="verify-notice-title" className="font-semibold">{t.title}</h2>
    <p className="mt-1 text-sm">{t.body(user.email)}</p>
    <button type="button" className="btn-secondary mt-3" disabled={busy || outcome === "sent"} onClick={() => void resend()}>{busy ? t.sending : t.resend}</button>
    {outcome && <p role="status" className={`mt-2 text-sm ${outcome === "sent" || outcome === "already" ? "" : "text-bad"}`}>{t[outcome]}</p>}
  </section>;
}
