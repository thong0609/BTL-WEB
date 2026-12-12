"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { getCatalogHealth } from "@/lib/health";
import { useLocale, useMessages } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";
import { INTL_LOCALE } from "@/i18n/config";
import type { Messages } from "@/i18n/messages";

type State =
  | { kind: "idle" | "loading" }
  | { kind: "success"; checkedAt: Date }
  | { kind: "error"; cause: unknown; requestId?: string };

export function ConnectionCheck() {
  const m: Messages = useMessages();
  const t = m.admin.connection;
  const locale = useLocale();
  const [state, setState] = useState<State>({ kind: "idle" });
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  async function check() {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setState({ kind: "loading" });
    try {
      await getCatalogHealth(controller.signal);
      if (!controller.signal.aborted) {
        setState({ kind: "success", checkedAt: new Date() });
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setState({ kind: "error", cause: error, requestId: error instanceof ApiError ? error.requestId : undefined });
      }
    }
  }

  return (
    <section aria-label={t.result} aria-busy={state.kind === "loading"} className="panel">
      <div role="status" aria-live="polite" className="min-h-24">
        {state.kind === "idle" && <><h2 className="font-semibold">{t.idle}</h2><p className="mt-2 text-sm text-ink-soft">{t.idleText}</p></>}
        {state.kind === "loading" && <p className="font-medium text-cobalt">{t.checking}</p>}
        {state.kind === "success" && <><h2 className="font-semibold text-ok">{t.ok}</h2><p className="mt-2 text-sm text-ink-soft">{t.okText(state.checkedAt.toLocaleTimeString(INTL_LOCALE[locale]))}</p></>}
        {state.kind === "error" && <><h2 className="font-semibold text-bad">{t.failed}</h2><p className="mt-2 text-sm text-ink-soft">{adminErrorText(state.cause, t.failedText, m)}</p>{state.requestId && <p className="mt-2 break-all text-xs text-muted">{t.requestId(state.requestId)}</p>}</>}
      </div>
      <button type="button" onClick={check} disabled={state.kind === "loading"} className="btn-primary mt-5">
        {state.kind === "loading" ? t.busy : state.kind === "idle" ? t.check : t.again}
      </button>
    </section>
  );
}
