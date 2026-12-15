"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError } from "@/lib/api-client";
import { ADDRESS_LIMIT, addAddress, addressErrors, deleteAddress, labelMax, listAddresses, normalizeAddress, serverAddressErrors, updateAddress, type Address, type AddressErrors, type AddressInput } from "@/lib/addresses";
import { userError } from "@/lib/orders";
import { useAuth } from "@/lib/auth/provider";
import { useMessages } from "@/i18n/client";
import type { Messages } from "@/i18n/messages";
import { AddressFields, isWardIn, useDivisions } from "../address-fields";

type Say = (m: Messages) => string;
const BLANK: AddressInput = { label: null, recipientName: "", phone: "", provinceCode: "", wardCode: "", streetAddress: "", isDefault: false };
function problem(error: unknown): Say {
  return (m) => {
    const known = m.addressBook.errors;
    return error instanceof ApiError && error.code in known ? known[error.code as keyof typeof known] : userError(error, m, "auth");
  };
}

/** The customer's own address book. Admins have none, and cannot see a customer's. */
export function AddressBook() {
  const m = useMessages();
  const t = m.addressBook;
  const { authorizedRequest } = useAuth();
  const [items, setItems] = useState<Address[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [editing, setEditing] = useState<string | null>(null); // "new" or an address id
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Say | null>(null);
  const [error, setError] = useState<Say | null>(null);
  const units = useDivisions();

  const reload = useCallback(async (signal?: AbortSignal) => {
    try { const all = await listAddresses(authorizedRequest, signal); if (!signal?.aborted) { setItems(all); setLoadFailed(false); } }
    catch { if (!signal?.aborted) setLoadFailed(true); }
  }, [authorizedRequest]);
  useEffect(() => { const c = new AbortController(); void reload(c.signal); return () => c.abort(); }, [reload]);

  /** Runs a change and reloads the book; the error, if any, is returned for the form to mark fields. */
  async function act(work: () => Promise<unknown>, done: Say): Promise<unknown> {
    setBusy(true); setError(null); setNotice(null);
    try { await work(); setNotice(() => done); setEditing(null); setConfirming(null); await reload(); return null; }
    catch (e) { setError(() => problem(e)); if (e instanceof ApiError && e.code === "NOT_FOUND") await reload(); return e; }
    finally { setBusy(false); }
  }

  const full = (items?.length ?? 0) >= ADDRESS_LIMIT;
  return <section className="mt-6 border-t border-rule pt-6" aria-labelledby="address-book-title">
    <div className="flex items-baseline justify-between gap-3">
      <h2 id="address-book-title" className="text-sm font-bold">{t.title}</h2>
      {items && <span className="text-xs text-muted">{t.count(items.length, ADDRESS_LIMIT)}</span>}
    </div>
    <p className="mt-1 text-xs text-ink-soft">{t.lead}</p>
    {loadFailed && <p role="alert" className="mt-3 text-sm text-bad">{t.loadFailed} <button type="button" className="underline font-semibold" onClick={() => void reload()}>{m.address.retry}</button></p>}
    {!items && !loadFailed && <p role="status" className="mt-3 text-sm text-ink-soft">{t.loading}</p>}
    {items && !items.length && editing !== "new" && <p className="mt-3 text-sm text-ink-soft">{t.empty}</p>}
    {items && <ul className="mt-3 space-y-3">{items.map((a) => <li key={a.id} className="rounded-lg border border-rule p-3 text-sm" data-address-id={a.id}>
      {editing === a.id
        ? <AddressForm initial={a} units={units} busy={busy} onCancel={() => setEditing(null)} onSave={(body) => act(() => updateAddress(authorizedRequest, a.id, body), (x) => x.addressBook.updated)} />
        : <>
          <p className="font-medium">{a.label ?? a.recipientName}{a.isDefault && <span className="ml-2 rounded bg-ok/10 px-1.5 py-0.5 text-xs text-ok">{t.isDefault}</span>}</p>
          <p className="mt-1 text-ink-soft">{a.recipientName} · {a.phone}</p>
          <p className="mt-1 break-words">{a.fullAddress ?? a.streetAddress}</p>
          {!a.current && <p className="mt-1 text-xs text-bad">{t.stale}</p>}
          {confirming === a.id
            ? <div className="mt-2 flex flex-wrap items-center gap-3"><span>{t.confirmRemove}</span><button type="button" className="text-link text-bad" disabled={busy} onClick={() => void act(() => deleteAddress(authorizedRequest, a.id), (x) => x.addressBook.removed)}>{t.remove}</button><button type="button" className="text-link" disabled={busy} onClick={() => setConfirming(null)}>{t.cancel}</button></div>
            : <div className="mt-2 flex flex-wrap gap-3">
              <button type="button" className="text-link" disabled={busy || editing !== null} onClick={() => { setEditing(a.id); setNotice(null); setError(null); }} aria-label={`${t.edit}: ${a.label ?? a.streetAddress}`}>{t.edit}</button>
              <button type="button" className="text-link" disabled={busy || editing !== null} onClick={() => setConfirming(a.id)} aria-label={`${t.remove}: ${a.label ?? a.streetAddress}`}>{t.remove}</button>
              {!a.isDefault && a.current && <button type="button" className="text-link" disabled={busy || editing !== null} onClick={() => void act(() => updateAddress(authorizedRequest, a.id, { isDefault: true }), (x) => x.addressBook.updated)}>{t.makeDefault}</button>}
            </div>}
        </>}
    </li>)}</ul>}
    {editing === "new" && <div className="mt-3 rounded-lg border border-rule p-3"><AddressForm initial={null} units={units} busy={busy} onCancel={() => setEditing(null)} onSave={(body) => act(() => addAddress(authorizedRequest, body), (x) => x.addressBook.added)} /></div>}
    {items && editing === null && (full
      ? <p className="mt-3 text-sm text-muted">{t.full(ADDRESS_LIMIT)}</p>
      : <button type="button" className="btn-secondary mt-3 w-full" disabled={busy} onClick={() => { setEditing("new"); setNotice(null); setError(null); }}>{t.add}</button>)}
    {notice && <p role="status" className="mt-3 text-sm text-ok">{notice(m)}</p>}
    {error && <p id="address-book-error" role="alert" className="mt-3 text-sm text-bad">{error(m)}</p>}
  </section>;
}

type FormProps = { initial: Address | null; units: ReturnType<typeof useDivisions>; busy: boolean; onCancel: () => void; onSave: (body: AddressInput) => Promise<unknown> };
function AddressForm({ initial, units, busy, onCancel, onSave }: FormProps) {
  const m = useMessages();
  const t = m.addressBook;
  const [value, setValue] = useState<AddressInput>(initial ? { label: initial.label, recipientName: initial.recipientName, phone: initial.phone, provinceCode: initial.provinceCode, wardCode: initial.current ? initial.wardCode : "", streetAddress: initial.streetAddress, isDefault: initial.isDefault } : BLANK);
  const [errors, setErrors] = useState<AddressErrors>({});
  const change = (next: AddressInput, field: keyof AddressErrors) => { setValue(next); if (errors[field]) setErrors({ ...errors, [field]: undefined }); };
  const field = (name: keyof AddressErrors) => (errors[name] ? "field border-bad" : "field");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = normalizeAddress(value);
    const found = addressErrors(body, isWardIn(units.divisions));
    setErrors(found);
    if (Object.keys(found).length) {
      event.currentTarget.querySelector<HTMLElement>(`[aria-invalid="true"]`)?.focus();
      return;
    }
    // isDefault is only ever sent as true: the default moves when another address takes it.
    const failure = await onSave({ ...body, isDefault: body.isDefault ? true : undefined });
    if (failure) setErrors(serverAddressErrors(failure));
  }
  return <form onSubmit={submit} noValidate className="space-y-3" aria-label={initial ? t.edit : t.add}>
    <fieldset disabled={busy} className="space-y-3">
      <label className="field-label">{t.label}<input name="label" className={field("label")} maxLength={labelMax} placeholder={t.labelPlaceholder} value={value.label ?? ""} aria-invalid={!!errors.label} onChange={(e) => change({ ...value, label: e.target.value }, "label")} /></label>
      {errors.label && <p className="text-sm text-bad">{t.labelTooLong}</p>}
      <label className="field-label">{t.recipientName}<input name="recipientName" className={field("recipientName")} autoComplete="shipping name" maxLength={150} value={value.recipientName} aria-invalid={!!errors.recipientName} onChange={(e) => change({ ...value, recipientName: e.target.value }, "recipientName")} /></label>
      {errors.recipientName && <p className="text-sm text-bad">{m.orders.recipient.name}</p>}
      <label className="field-label">{t.phone}<input name="phone" type="tel" inputMode="tel" autoComplete="shipping tel" className={field("phone")} value={value.phone} aria-invalid={!!errors.phone} onChange={(e) => change({ ...value, phone: e.target.value }, "phone")} /></label>
      {errors.phone && <p className="text-sm text-bad">{m.orders.recipient.phone}</p>}
      <AddressFields idPrefix={initial ? `book-${initial.id}` : "book-new"} value={value} errors={errors} units={units} onChange={(place, name) => change({ ...value, ...place }, name)} />
      {!initial?.isDefault && <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="isDefault" checked={!!value.isDefault} onChange={(e) => setValue({ ...value, isDefault: e.target.checked })} />{t.defaultBox}</label>}
    </fieldset>
    <div className="flex gap-3">
      <button className="btn-primary flex-1" disabled={busy}>{busy ? t.saving : t.save}</button>
      <button type="button" className="btn-secondary" disabled={busy} onClick={onCancel}>{t.cancel}</button>
    </div>
  </form>;
}
