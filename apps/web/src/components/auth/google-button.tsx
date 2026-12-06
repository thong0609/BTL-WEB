"use client";

import { useEffect, useRef, useState } from "react";
import { browserFlowEnv } from "@/lib/auth/google-browser";
import { createGoogleFlow, googleStartUrl } from "@/lib/auth/google-flow";
import type { GoogleFlow } from "@/lib/auth/google-flow";
import { settleLogin } from "@/lib/auth/google-settle";
import { useAuth } from "@/lib/auth/provider";

/**
 * "Continue with Google" for the login and register pages. Opens the popup, waits for the
 * result, then asks the server for the session the callback just set up. The page's own
 * signed-in rule then moves the user on.
 */
export function GoogleSignInButton({ disabled = false, onStart }: { disabled?: boolean; onStart?: () => void }) {
  const auth = useAuth();
  const { restore } = auth;
  const flowRef = useRef<GoogleFlow | null>(null);
  const mounted = useRef(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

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

  async function onClick() {
    const flow = flowRef.current;
    if (flow === null || busy) return;
    setNotice(null);
    onStart?.();

    // Must happen inside the click, before any await.
    const attempt = flow.open();
    if (attempt.kind === "busy") return;
    setBusy(true);
    if (attempt.kind === "blocked") {
      // No popup allowed: use the whole-page fallback. The server sends the result back to /login.
      window.location.assign(googleStartUrl({ intent: "login", display: "redirect" }));
      return;
    }
    attempt.go(googleStartUrl({ intent: "login", display: "popup" }));
    const outcome = await attempt.result;
    const decision = await settleLogin(outcome, { restore, isMounted: () => mounted.current });
    if (decision === null) return;
    // "signed-in": the page's own signed-in rule moves the user on; nothing to show.
    if (decision.kind === "show-message" || decision.kind === "show-cancelled") setNotice(decision.message);
    setBusy(false);
  }

  return (
    <div className="mt-6">
      <div className="flex items-center gap-3 text-xs text-neutral-500" aria-hidden="true">
        <span className="h-px flex-1 bg-neutral-200" />
        hoặc
        <span className="h-px flex-1 bg-neutral-200" />
      </div>
      <button
        type="button"
        onClick={onClick}
        disabled={disabled || busy}
        className="mt-4 w-full py-2 px-4 border border-black rounded text-sm font-semibold hover:bg-neutral-100 disabled:bg-neutral-100 disabled:text-neutral-500"
      >
        {busy ? "Đang chờ Google..." : "Tiếp tục với Google"}
      </button>
      {notice ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {notice}
        </p>
      ) : null}
    </div>
  );
}
