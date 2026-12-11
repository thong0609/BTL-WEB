"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { getCatalogHealth } from "@/lib/health";

type State =
  | { kind: "idle" | "loading" }
  | { kind: "success"; checkedAt: string }
  | { kind: "error"; message: string; requestId?: string };

export function ConnectionCheck() {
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
        setState({ kind: "success", checkedAt: new Date().toLocaleTimeString("vi-VN") });
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setState({ kind: "error", message: error instanceof ApiError ? error.message : "Không kiểm tra được kết nối.", requestId: error instanceof ApiError ? error.requestId : undefined });
      }
    }
  }

  return (
    <section aria-label="Kết quả kiểm tra" aria-busy={state.kind === "loading"} className="panel">
      <div role="status" aria-live="polite" className="min-h-24">
        {state.kind === "idle" && <><h2 className="font-semibold">Sẵn sàng kiểm tra</h2><p className="mt-2 text-sm text-ink-soft">Bấm nút bên dưới để gửi yêu cầu.</p></>}
        {state.kind === "loading" && <p className="font-medium text-cobalt">Đang kiểm tra kết nối…</p>}
        {state.kind === "success" && <><h2 className="font-semibold text-ok">Kết nối thành công</h2><p className="mt-2 text-sm text-ink-soft">Catalog đang hoạt động · Kiểm tra lúc {state.checkedAt}</p></>}
        {state.kind === "error" && <><h2 className="font-semibold text-bad">Kiểm tra thất bại</h2><p className="mt-2 text-sm text-ink-soft">{state.message}</p>{state.requestId && <p className="mt-2 break-all text-xs text-muted">Mã yêu cầu: {state.requestId}</p>}</>}
      </div>
      <button type="button" onClick={check} disabled={state.kind === "loading"} className="btn-primary mt-5">
        {state.kind === "loading" ? "Đang kiểm tra…" : state.kind === "idle" ? "Kiểm tra kết nối" : "Kiểm tra lại"}
      </button>
    </section>
  );
}
