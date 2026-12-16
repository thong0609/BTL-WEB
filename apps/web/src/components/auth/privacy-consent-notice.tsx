"use client";

import Link from "next/link";
import { useState } from "react";
import { useMessages } from "@/i18n/client";
import { POLICY_VERSION } from "@/i18n/messages/policies";
import type { OrderRequester } from "@/lib/orders";
import type { AuthUser } from "@/lib/auth/session";

/**
 * Asks an account that never agreed to the privacy policy (made before DEC-35, or with Google)
 * to agree now. Nothing is blocked meanwhile: the shop records the answer.
 */
export function PrivacyConsentNotice({ user, request, onAgreed, className = "" }: { user: AuthUser; request: OrderRequester; onAgreed?: () => void; className?: string }) {
  const t = useMessages().account.consent;
  const [state, setState] = useState<"idle" | "busy" | "done" | "failed">("idle");
  if (user.privacyPolicyVersion !== null || state === "done") return null;

  async function agree() {
    setState("busy");
    try {
      await request<void>("/users/me/privacy-consent", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ policyVersion: POLICY_VERSION }) });
      setState("done");
      onAgreed?.();
    } catch { setState("failed"); }
  }

  return <section className={`alert-info ${className}`} aria-labelledby="consent-title">
    <h2 id="consent-title" className="font-semibold">{t.title}</h2>
    <p className="mt-1 text-sm">{t.before}<Link href="/policies/terms" className="text-link">{t.terms}</Link>{t.and}<Link href="/policies/privacy" className="text-link">{t.privacy}</Link>{t.after}</p>
    <button type="button" className="btn-secondary mt-3" disabled={state === "busy"} onClick={() => void agree()}>{state === "busy" ? t.saving : t.agree}</button>
    {state === "failed" && <p role="alert" className="mt-2 text-sm text-bad">{t.failed}</p>}
  </section>;
}
