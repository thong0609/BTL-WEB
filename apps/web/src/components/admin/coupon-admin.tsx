"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { SessionGate, type Session } from "@/components/order-session";
import { useLocale, useMessages } from "@/i18n/client";
import { adminErrorText } from "@/i18n/errors";
import { formatDateTime } from "@/i18n/format";
import { ApiError } from "@/lib/api-client";
import { EMPTY_COUPON_FORM, couponFormInput, couponState, createAdminCoupon, describeCoupon, fetchAdminCoupons, patchAdminCoupon, type Coupon, type CouponForm, type CouponState } from "@/lib/coupons";

export function CouponAdmin() {
  return <SessionGate admin>{(session) => <Coupons session={session} />}</SessionGate>;
}

const STATE_STYLE: Record<CouponState, string> = {
  active: "border-ok/40 bg-ok/10 text-ok",
  scheduled: "border-cobalt/30 bg-cobalt-wash text-cobalt-dark",
  off: "border-rule bg-plate text-ink-soft",
  expired: "border-rule bg-plate text-ink-soft",
  usedUp: "border-bad/30 bg-bad/10 text-bad",
};

function Coupons({ session }: { session: Session }) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.admin.coupons;
  const [coupons, setCoupons] = useState<Coupon[] | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const [form, setForm] = useState<CouponForm>(EMPTY_COUPON_FORM);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [now] = useState(() => new Date());

  useEffect(() => {
    const controller = new AbortController();
    fetchAdminCoupons(session.request, controller.signal)
      .then((items) => { if (!controller.signal.aborted) { setCoupons(items); setLoadError(null); } })
      .catch((e: unknown) => { if (!controller.signal.aborted) setLoadError(e); });
    return () => controller.abort();
  }, [session.request, tick]);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  const set = <K extends keyof CouponForm>(key: K) => (value: CouponForm[K]) => { setForm((f) => ({ ...f, [key]: value })); setProblem(null); };

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDone(null);
    const checked = couponFormInput(form);
    if (!checked.ok) { setProblem(t.problems[checked.problem]); return; }
    setBusy(true); setProblem(null);
    try {
      const created = await createAdminCoupon(checked.input, session.request);
      setForm(EMPTY_COUPON_FORM);
      setDone(t.created(created.code));
      reload();
    } catch (e) {
      setProblem(e instanceof ApiError && e.code === "CONFLICT" ? t.duplicate : adminErrorText(e, t.createFailed, m));
    } finally { setBusy(false); }
  }

  async function toggle(coupon: Coupon) {
    setBusy(true); setDone(null); setProblem(null);
    try {
      const saved = await patchAdminCoupon(coupon.id, { isActive: !coupon.isActive, expectedVersion: coupon.version }, session.request);
      setDone(saved.isActive ? t.turnedOn(saved.code) : t.turnedOff(saved.code));
      reload();
    } catch (e) {
      setProblem(e instanceof ApiError && e.code === "CONFLICT" ? t.stale : adminErrorText(e, t.updateFailed, m));
      reload();
    } finally { setBusy(false); }
  }

  const input = "field mt-1";
  return <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
    <section className="panel overflow-x-auto" aria-labelledby="coupon-list">
      <div className="flex items-center justify-between gap-4">
        <h2 id="coupon-list" className="text-xl font-bold">{t.listTitle}</h2>
        <button type="button" className="btn-secondary" onClick={reload}>{m.admin.common.reload}</button>
      </div>
      {loadError !== null ? <p role="alert" className="alert-error mt-4">{adminErrorText(loadError, t.loadFailed, m)}</p>
        : coupons === null ? <p role="status" className="mt-4 text-sm text-ink-soft">{t.loading}</p>
        : coupons.length === 0 ? <p className="mt-4 text-sm text-ink-soft">{t.empty}</p>
        : <table className="mt-4 w-full min-w-[40rem] text-left text-sm">
          <caption className="sr-only">{t.listTitle}</caption>
          <thead className="border-b border-rule text-xs uppercase tracking-wide text-muted">
            <tr><th className="py-2 pr-3">{t.columns.code}</th><th className="py-2 pr-3">{t.columns.offer}</th><th className="py-2 pr-3">{t.columns.used}</th><th className="py-2 pr-3">{t.columns.ends}</th><th className="py-2 pr-3">{t.columns.state}</th><th className="py-2"><span className="sr-only">{m.admin.common.actions}</span></th></tr>
          </thead>
          <tbody className="divide-y divide-rule">{coupons.map((coupon) => {
            const state = couponState(coupon, now);
            return <tr key={coupon.id} className="align-top">
              <td className="py-3 pr-3"><span className="font-mono font-semibold">{coupon.code}</span>{coupon.description && <span className="mt-1 block text-xs text-muted">{coupon.description}</span>}</td>
              <td className="py-3 pr-3">{describeCoupon(coupon, m, locale)}<span className="mt-1 block text-xs text-muted">{coupon.perCustomerLimit === null ? t.anyTimes : t.perCustomer(coupon.perCustomerLimit)}</span></td>
              <td className="py-3 pr-3 tabular-nums">{coupon.usageLimit === null ? t.usedOpen(coupon.usedCount) : t.usedOf(coupon.usedCount, coupon.usageLimit)}</td>
              <td className="py-3 pr-3">{coupon.endsAt ? formatDateTime(coupon.endsAt, locale) : t.noEnd}</td>
              <td className="py-3 pr-3"><span className={`inline-block whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-semibold ${STATE_STYLE[state]}`}>{t.states[state]}</span></td>
              <td className="py-3 text-right"><button type="button" className="text-link whitespace-nowrap" disabled={busy} onClick={() => void toggle(coupon)} aria-label={coupon.isActive ? t.turnOffAria(coupon.code) : t.turnOnAria(coupon.code)}>{coupon.isActive ? t.turnOff : t.turnOn}</button></td>
            </tr>;
          })}</tbody>
        </table>}
    </section>
    <section className="panel h-fit" aria-labelledby="coupon-new">
      <h2 id="coupon-new" className="text-xl font-bold">{t.newTitle}</h2>
      <form className="mt-4 space-y-4" onSubmit={create} noValidate>
        <fieldset disabled={busy} className="space-y-4">
          <label className="field-label">{t.fields.code}<input className={`${input} font-mono uppercase`} value={form.code} onChange={(e) => set("code")(e.target.value)} maxLength={32} autoComplete="off" spellCheck={false} placeholder="SALE10" required /></label>
          <fieldset>
            <legend className="field-label">{t.fields.kind}</legend>
            <div className="mt-1 flex gap-4 text-sm">
              <label className="flex items-center gap-2"><input type="radio" name="kind" checked={form.kind === "percent"} onChange={() => set("kind")("percent")} />{t.fields.percent}</label>
              <label className="flex items-center gap-2"><input type="radio" name="kind" checked={form.kind === "amount"} onChange={() => set("kind")("amount")} />{t.fields.amount}</label>
            </div>
          </fieldset>
          <label className="field-label">{form.kind === "percent" ? t.fields.percentValue : t.fields.amountValue}<input className={`${input} tabular-nums`} inputMode="numeric" value={form.value} onChange={(e) => set("value")(e.target.value)} placeholder={form.kind === "percent" ? "10" : "50000"} required /></label>
          {form.kind === "percent" && <label className="field-label">{t.fields.maxDiscount}<input className={`${input} tabular-nums`} inputMode="numeric" value={form.maxDiscount} onChange={(e) => set("maxDiscount")(e.target.value)} placeholder={t.fields.optional} /></label>}
          <label className="field-label">{t.fields.minSubtotal}<input className={`${input} tabular-nums`} inputMode="numeric" value={form.minSubtotal} onChange={(e) => set("minSubtotal")(e.target.value)} placeholder={t.fields.optional} /></label>
          <label className="field-label">{t.fields.endsAt}<input className={input} type="datetime-local" value={form.endsAt} onChange={(e) => set("endsAt")(e.target.value)} /></label>
          <div className="grid grid-cols-2 gap-3">
            <label className="field-label">{t.fields.usageLimit}<input className={`${input} tabular-nums`} inputMode="numeric" value={form.usageLimit} onChange={(e) => set("usageLimit")(e.target.value)} placeholder={t.fields.unlimited} /></label>
            <label className="field-label">{t.fields.perCustomerLimit}<input className={`${input} tabular-nums`} inputMode="numeric" value={form.perCustomerLimit} onChange={(e) => set("perCustomerLimit")(e.target.value)} placeholder={t.fields.unlimited} /></label>
          </div>
          <label className="field-label">{t.fields.description}<input className={input} value={form.description} onChange={(e) => set("description")(e.target.value)} maxLength={500} placeholder={t.fields.optional} /></label>
          <p className="text-xs leading-5 text-muted">{t.rule}</p>
          <button className="btn-primary w-full">{busy ? m.admin.common.saving : t.submit}</button>
        </fieldset>
      </form>
      {problem && <p role="alert" className="alert-error mt-4">{problem}</p>}
      {done && <p role="status" className="alert-info mt-4">{done}</p>}
    </section>
  </div>;
}
