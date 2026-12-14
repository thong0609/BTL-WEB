"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api-client";
import { mutate, readPending, type PendingRequest } from "@/lib/order-intent";
import { ORDER_ACTIONS, actionPath, awaitingTransfer, isUuid, orderBase, orderGet, orderPost, parseAction, parseOrder, shouldPoll, userError, type Order, type OrderAction } from "@/lib/orders";
import { QuoteSummary } from "./order-checkout";
import { StatusBadge } from "./order-list";
import { SessionGate, type Session } from "./order-session";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDateTime } from "@/i18n/format";
import type { Messages } from "@/i18n/messages";

/** A message kept as a wording, so it is written in the language the page shows when it renders. */
type Say = { say: (m: Messages) => string };
const say = (wording: (m: Messages) => string): Say => ({ say: wording });
const failed = (e: unknown): Say => say((m) => userError(e, m));

export function OrderDetail({ id, admin = false }: { id: string; admin?: boolean }) {
  const m = useMessages();
  if (!isUuid(id)) return <p role="alert" className="panel">{m.orderDetail.invalidId}</p>;
  return <SessionGate admin={admin}>{(session) => <Detail key={id} session={session} id={id} admin={admin} />}</SessionGate>;
}
function Detail({ session, id, admin }: { session: Session; id: string; admin: boolean }) {
  const m = useMessages();
  const locale = useLocale();
  const [order, setOrder] = useState<Order | null>(null), [error, setError] = useState<Say | null>(null), [notice, setNotice] = useState<Say | null>(null);
  const [revision, setRevision] = useState(0), [busy, setBusy] = useState(false), [needsRead, setNeedsRead] = useState(false);
  const [selected, setSelected] = useState<OrderAction | null>(null), [pending, setPending] = useState<PendingRequest | null>(null);
  const active = useRef(false);
  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      try {
        for (const action of ORDER_ACTIONS) {
          if (!admin && action !== "CANCEL") continue;
          const found = readPending(sessionStorage, session.user.id, actionPath(id, action, admin));
          if (found && !cancelled) { setPending(found); break; }
        }
      } catch { if (!cancelled) setError(say((t) => t.orderDetail.pendingUnreadable)); }
    });
    return () => { cancelled = true; };
  }, [id, admin, session.user.id]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      let poll = true;
      try {
        const result = await orderGet(`${orderBase(admin)}/${id}`, session.request, parseOrder, controller.signal);
        if (result.id !== id || (!admin && result.customerId !== session.user.id)) throw new ApiError("Invalid order reference", "INVALID_RESPONSE", 502);
        if (!controller.signal.aborted) { setOrder(result); setError(null); setNeedsRead(false); poll = shouldPoll(result); }
      } catch (e) {
        if (!controller.signal.aborted) { setError(failed(e)); poll = !(e instanceof ApiError && [401, 403, 404].includes(e.status)); }
      } finally {
        if (!controller.signal.aborted && poll) timer = setTimeout(() => { if (document.visibilityState === "visible") setRevision((n) => n + 1); else timer = setTimeout(() => setRevision((n) => n + 1), 15000); }, 5000);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, admin, revision, session.request, session.user.id]);
  async function send(path: string, body: unknown) {
    if (active.current) return;
    active.current = true; setBusy(true); setError(null); setNotice(null);
    try {
      const result = await mutate(sessionStorage, session.user.id, path, body, (intent) => orderPost(intent.path, session.request, intent.body, (value) => {
        const parsed = parseAction(value);
        if (parsed.orderId !== id) throw new ApiError("Invalid action reference", "INVALID_RESPONSE", 502);
        return parsed;
      }, intent.key));
      setPending(null); setSelected(null); setNeedsRead(true);
      setNotice(say((t) => result.workflowState === "DONE" ? t.orderDetail.done : t.orderDetail.accepted));
    } catch (e) {
      try { setPending(readPending(sessionStorage, session.user.id, path)); } catch { /* Preserve the original error. */ }
      setError(failed(e));
    } finally { active.current = false; setBusy(false); setRevision((n) => n + 1); }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !order || pending) return;
    const data = new FormData(event.currentTarget);
    const body = selected === "CANCEL" || selected === "RECORD_EXCEPTION" ? { reason: String(data.get("reason")).trim() } : selected === "COMPLETE" ? { delivered: data.get("delivered") === "on", ...(order.paymentMethod === "COD" ? { codCollected: data.get("codCollected") === "on" } : {}) } : {};
    await send(actionPath(id, selected, admin), body);
  }
  return <>
    <div className="mb-6 flex flex-wrap items-center gap-4"><Link href={orderBase(admin)} className="text-link text-sm">{m.orderDetail.back}</Link><button className="btn-secondary ml-auto" disabled={busy} onClick={() => setRevision((n) => n + 1)}>{m.orderDetail.reload}</button></div>
    {error && <p role="alert" className="alert-error mb-6">{error.say(m)}</p>}
    {notice && <p role="status" className="mb-6 rounded-lg bg-cobalt-wash p-4 text-ink">{notice.say(m)}</p>}
    {pending && <div role="status" className="panel mb-6 border-enter"><p>{m.orderDetail.pending}</p><button className="btn-primary mt-4" disabled={busy} onClick={() => void send(pending.path, pending.body)}>{m.orderDetail.resend}</button></div>}
    {!order ? !error && <p role="status">{m.orderDetail.loading}</p> : <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
      <div className="space-y-6">
        <section className="panel"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl font-semibold">{order.orderNumber}</h2><StatusBadge status={order.status} /></div><p className="mt-2 text-sm text-muted">{m.orderDetail.placedAt(formatDateTime(order.createdAt, locale))}</p>
          {shouldPoll(order) && <p role="status" className="alert-info mt-4">{m.orderDetail.processing}</p>}
          {order.workflow.requiresAttention && <p role="status" className="alert-error mt-4">{m.orderDetail.attention}</p>}
          <QuoteSummary quote={order} />
        </section>
        <section className="panel"><h2 className="text-lg font-semibold">{m.orderDetail.history}</h2><ol className="mt-4 space-y-5">{order.history.map((history, index) => <li key={`${history.createdAt}-${index}`} className="border-l-2 border-rule pl-4"><p className="font-medium">{m.orders.status[history.toStatus]}</p><p className="mt-1 text-xs text-muted">{formatDateTime(history.createdAt, locale)}</p>{history.reason && <p className="mt-2 break-words text-sm">{history.reason}</p>}</li>)}</ol></section>
      </div>
      <div className="space-y-6">
        <section className="panel"><h2 className="text-lg font-semibold">{m.orderDetail.recipient}</h2><address className="mt-4 space-y-2 break-words text-sm not-italic"><p>{order.recipient.name}</p><p>{order.recipient.phone}</p><p>{order.recipient.address}</p></address>{order.note && <p className="mt-4 break-words text-sm text-muted">{m.orderDetail.note(order.note)}</p>}<hr className="my-5 border-rule" /><h3 className="font-medium">{m.orderDetail.payment}</h3><p className="mt-2 text-sm">{m.orders.methods[order.paymentMethod]}</p><p className="mt-1 text-sm text-ink-soft">{order.paymentStatus ? m.orders.payment[order.paymentStatus] : m.orders.paymentStarting}</p>{!admin && awaitingTransfer(order) && <Link href={`/orders/${order.id}/pay`} className="btn-primary mt-4 inline-block">{m.orderDetail.payNow}</Link>}</section>
        <section className="panel"><h2 className="text-lg font-semibold">{m.orderDetail.actions}</h2>
          {!order.allowedActions.length && <p className="mt-4 text-sm text-muted">{m.orderDetail.noActions}</p>}
          <div className="mt-4 flex flex-wrap gap-2">{order.allowedActions.map((action) => <button key={action} disabled={busy || !!pending || needsRead} className={action === "CANCEL" ? "btn-secondary text-bad" : "btn-secondary"} onClick={() => setSelected(action)}>{m.orders.actions[action]}</button>)}</div>
          {selected && order.allowedActions.includes(selected) && !pending && <form className="mt-5 space-y-4 border-t border-rule pt-5" onSubmit={submit}>
            <h3 className="font-medium">{m.orders.actions[selected]}</h3>
            {(selected === "CANCEL" || selected === "RECORD_EXCEPTION") && <label className="field-label">{m.orderDetail.reason}<textarea name="reason" className="field" required minLength={1} maxLength={1000} disabled={busy} /></label>}
            {selected === "DISPATCH" && <p className="text-sm text-ink-soft">{m.orderDetail.dispatchHint}</p>}
            {selected === "COMPLETE" && <><label className="flex gap-3 text-sm"><input type="checkbox" name="delivered" required disabled={busy} />{m.orderDetail.delivered}</label>{order.paymentMethod === "COD" && <label className="flex gap-3 text-sm"><input type="checkbox" name="codCollected" required disabled={busy} />{m.orderDetail.codCollected}</label>}</>}
            <div className="flex gap-3"><button className="btn-primary" disabled={busy || needsRead}>{busy ? m.orderDetail.sending : m.orderDetail.confirm}</button><button type="button" className="btn-secondary" disabled={busy} onClick={() => setSelected(null)}>{m.orderDetail.cancel}</button></div>
          </form>}
        </section>
      </div>
    </div>}
  </>;
}
