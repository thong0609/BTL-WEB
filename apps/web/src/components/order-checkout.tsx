"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { fetchProductDetail, formatVND, type Product } from "@/lib/catalog";
import { ProductVisual } from "./shop/product-visual";
import { ApiError } from "@/lib/api-client";
import { cartKey, mutate, readPending, saveCart, type PendingRequest } from "@/lib/order-intent";
import { couponError, createPayload, formatMoney, normalizeCouponCode, paymentMethodOf, normalizeRecipient, object, orderPost, parseAccepted, parseCart, parseQuote, freeShippingGap, RECIPIENT_FIELDS, recipientErrors, serverRecipientErrors, userError, type CartItem, type CreateOrder, type Quote, type RecipientErrors, type RecipientField, type RecipientInput } from "@/lib/orders";
import { ADDRESS_LIMIT, addAddress, addressOf, listAddresses, recipientOf, type Address } from "@/lib/addresses";
import { AddressFields, isWardIn, useDivisions } from "./address-fields";
import { SessionGate, type Session } from "./order-session";
import { EmailVerifyNotice } from "./auth/email-verify-notice";
import { needsVerification } from "@/lib/auth/email-verification";
import { useLocale, useMessages } from "@/i18n/client";
import type { Messages } from "@/i18n/messages";

/** A message kept as a wording, so it is written in the language the page shows when it renders. */
type Say = { say: (m: Messages) => string };
const say = (wording: (m: Messages) => string): Say => ({ say: wording });
const failed = (e: unknown): Say => say((m) => userError(e, m));

function subscribe(listener: () => void) { window.addEventListener("commerce:cart-changed", listener); return () => window.removeEventListener("commerce:cart-changed", listener); }
function snapshot() { try { return sessionStorage.getItem(cartKey) ?? "[]"; } catch { return "[]"; } }
function browserCart(raw: string) { try { return parseCart(JSON.parse(raw)); } catch { return []; } }
/** Names and photos for the cart lines; the cart itself stores only ids and quantities. */
function useCartProducts(ids: string[]) {
  const key = ids.join(",");
  const [found, setFound] = useState<Record<string, Product>>({});
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    for (const id of key.split(",")) {
      fetchProductDetail(id, controller.signal)
        .then((product) => { if (!controller.signal.aborted) setFound((all) => ({ ...all, [id]: product })); })
        .catch(() => { /* The line still shows, numbered, without a name. */ });
    }
    return () => controller.abort();
  }, [key]);
  return found;
}
export function OrderCheckout() { return <SessionGate>{(session) => <Checkout session={session} />}</SessionGate>; }
function Checkout({ session }: { session: Session }) {
  const router = useRouter();
  const m = useMessages();
  const locale = useLocale();
  const raw = useSyncExternalStore(subscribe, snapshot, () => "[]");
  const cart = browserCart(raw);
  const products = useCartProducts(cart.map((item) => item.productId));
  const [quote, setQuote] = useState<Quote | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState<Say | null>(null), [notice, setNotice] = useState<Say | null>(null);
  const [pending, setPending] = useState<PendingRequest | null>(null);
  const [fieldErrors, setFieldErrors] = useState<RecipientErrors>({});
  // The code in the quote, the text in the box, and why Order refused a code.
  const [coupon, setCoupon] = useState<string | null>(null);
  const [couponText, setCouponText] = useState("");
  const [couponProblem, setCouponProblem] = useState<Say | null>(null);
  // Who receives the order: typed in, or filled from a saved address (`choice` is its id).
  const [recipient, setRecipient] = useState<RecipientInput>({ name: "", phone: "", provinceCode: "", wardCode: "", streetAddress: "" });
  const [book, setBook] = useState<Address[] | null>(null);
  const [choice, setChoice] = useState("");
  const [keep, setKeep] = useState(false);
  const typed = useRef(false);
  const units = useDivisions();
  const active = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  function showFieldErrors(errors: RecipientErrors) {
    setFieldErrors(errors);
    const first = RECIPIENT_FIELDS.find((f) => errors[f]);
    if (first) form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  }
  useEffect(() => {
    // The address book only fills the form in: checkout works the same without it.
    const controller = new AbortController();
    listAddresses(session.request, controller.signal).then((all) => {
      const usable = all.filter((a) => a.current);
      setBook(usable);
      const preferred = usable.find((a) => a.isDefault) ?? usable[0];
      if (preferred && !typed.current) { setChoice(preferred.id); setRecipient(recipientOf(preferred)); }
    }).catch(() => { /* Typed in by hand instead. */ });
    return () => controller.abort();
  }, [session.request]);
  function choose(id: string) {
    setChoice(id); setFieldErrors({});
    const found = book?.find((a) => a.id === id);
    if (found) { setRecipient(recipientOf(found)); requoteFor(found.provinceCode); }
  }
  /** A quote shown for another province has another fee: ask again (Order would refuse the old one). */
  function requoteFor(province: string) {
    if (quote && province !== recipient.provinceCode) void getQuote(coupon, province);
  }
  function edit(next: RecipientInput, field: RecipientField) {
    typed.current = true;
    // A changed saved address is a new address: it may be kept in the book.
    setRecipient(next); setChoice(""); clearField(field);
    requoteFor(next.provinceCode);
  }
  /** Keeps what was typed in the book when asked; an order never waits on, or fails with, the book. */
  async function remember(r: RecipientInput) {
    if (!keep || choice || !book || book.length >= ADDRESS_LIMIT) return;
    try {
      const saved = await addAddress(session.request, addressOf(r));
      setBook([...book, saved]); setChoice(saved.id); setKeep(false);
    } catch { /* The order goes ahead. */ }
  }
  useEffect(() => {
    // Read after hydration; a reload can retry the exact saved body without retyping PII.
    Promise.resolve().then(() => {
      try { setPending(readPending(sessionStorage, session.user.id, "/orders")); }
      catch { setError(say((t) => t.checkout.pendingUnreadable)); }
    });
  }, [session.user.id]);
  // The fee is that of the province chosen (DEC-24); without one it is the highest.
  const quoteFor = (code: string | null, province = recipient.provinceCode) => orderPost("/orders/quote", session.request, { items: cart, ...(code ? { couponCode: code } : {}), ...(province ? { provinceCode: province } : {}) }, parseQuote);
  /** A new quote with the applied code; a code that stopped working is dropped, and said so. */
  async function getQuote(code: string | null = coupon, province = recipient.provinceCode) {
    if (active.current || !cart.length) return;
    active.current = true; setBusy(true); setError(null); setNotice(null);
    try {
      try { setQuote(await quoteFor(code, province)); }
      catch (e) {
        const reason = couponError(e, m, locale);
        if (!reason) throw e;
        setCoupon(null); setCouponProblem(say((t) => couponError(e, t, locale) ?? reason));
        setQuote(await quoteFor(null, province));
      }
    }
    catch (e) { setError(failed(e)); }
    finally { active.current = false; setBusy(false); }
  }
  /** Trying a code keeps the current quote and code when Order refuses the new one. */
  async function applyCoupon(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (active.current || !cart.length) return;
    const code = normalizeCouponCode(couponText);
    if (!code) { setCouponProblem(say((t) => t.checkout.coupon.malformed)); return; }
    active.current = true; setBusy(true); setError(null); setNotice(null); setCouponProblem(null);
    try { const fresh = await quoteFor(code); setQuote(fresh); setCoupon(fresh.couponCode); setCouponText(""); }
    catch (e) { setCouponProblem(couponError(e, m, locale) ? say((t) => couponError(e, t, locale) ?? "") : failed(e)); }
    finally { active.current = false; setBusy(false); }
  }
  function removeCoupon() {
    setCoupon(null); setCouponProblem(null);
    if (quote) void getQuote(null);
  }
  async function send(body: unknown) {
    if (active.current) return;
    active.current = true; setBusy(true); setError(null); setNotice(null);
    let accepted = false;
    try {
      const result = await mutate(sessionStorage, session.user.id, "/orders", body, (intent) => orderPost(intent.path, session.request, intent.body, parseAccepted, intent.key));
      accepted = true;
      setPending(null);
      try { saveCart([]); } catch { /* Accepted order remains navigable if storage becomes full. */ }
      // payOS orders go straight to the QR code; the others to the order page.
      router.push(paymentMethodOf((body as Partial<CreateOrder>).paymentMethod) === "PAYOS" ? `/orders/${result.orderId}/pay` : `/orders/${result.orderId}`);
    } catch (e) {
      try { setPending(readPending(sessionStorage, session.user.id, "/orders")); } catch { /* Keep original error. */ }
      if (e instanceof ApiError && e.code === "PRICE_CHANGED") {
        try { const fresh = parseQuote(object(e.details).quote); setQuote(fresh); setNotice(say((t) => t.checkout.priceChanged)); }
        catch { setQuote(null); }
      }
      const named = serverRecipientErrors(e);
      if (Object.keys(named).length) { showFieldErrors(named); setError(say((t) => t.checkout.recipientInvalid)); }
      else if (couponError(e, m, locale)) {
        // The code ran out (or ended) after the quote: the old total no longer holds.
        setCoupon(null); setQuote(null);
        setCouponProblem(say((t) => couponError(e, t, locale) ?? ""));
        setError(say((t) => t.checkout.coupon.requote));
      }
      else setError(failed(e));
    } finally {
      if (!accepted) { active.current = false; setBusy(false); }
    }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!quote || pending) return;
    const data = new FormData(event.currentTarget);
    // Checked here as well as by the browser: autofilled values skip minlength/pattern checks.
    const who = normalizeRecipient(recipient);
    const invalid = recipientErrors(who, isWardIn(units.divisions));
    showFieldErrors(invalid);
    if (Object.keys(invalid).length) { setError(null); return; }
    const body: CreateOrder = createPayload(quote, who, paymentMethodOf(data.get("paymentMethod")), String(data.get("note")).trim(), locale);
    await remember(who);
    await send(body);
  }
  function clearField(field: RecipientField) {
    if (fieldErrors[field]) setFieldErrors((current) => ({ ...current, [field]: undefined }));
  }
  function fieldClass(field: RecipientField) {
    return fieldErrors[field] ? "field border-bad" : "field";
  }
  function changeQuantity(item: CartItem, value: number) {
    if (!Number.isInteger(value) || value < 1 || value > 999) return;
    try { saveCart(cart.map((i) => i.productId === item.productId ? { ...i, quantity: value } : i)); setQuote(null); setNotice(null); }
    catch { setError(say((t) => t.checkout.cartSaveFailed)); }
  }
  return <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
    <section className="panel">
      <h2 className="text-2xl font-bold">{m.checkout.shipping}</h2>
      <p className="mt-2 text-sm text-ink-soft">{m.checkout.shippingLead}</p>
      <EmailVerifyNotice user={session.user} request={session.request} className="mt-5" />
      {pending && <div className="alert-info mt-5" role="status"><p>{m.checkout.pending}</p><button className="btn-primary mt-3" disabled={busy} onClick={() => void send(pending.body)}>{m.checkout.resend}</button></div>}
      <form ref={form} onSubmit={submit} noValidate className="mt-6 space-y-4">
        <fieldset disabled={busy || !!pending} className="space-y-4">
          {!!book?.length && <label className="field-label">{m.checkout.saved}<select name="savedAddress" className="field" value={choice} onChange={(e) => choose(e.target.value)}>
            {book.map((a) => <option key={a.id} value={a.id}>{m.checkout.savedLabel(a.label, a.fullAddress ?? a.streetAddress)}</option>)}
            <option value="">{m.checkout.otherAddress}</option>
          </select></label>}
          <div><label className="field-label">{m.checkout.name}<input name="name" className={fieldClass("name")} autoComplete="shipping name" required maxLength={150} value={recipient.name} aria-invalid={!!fieldErrors.name} aria-describedby={fieldErrors.name ? "name-error" : undefined} onChange={(e) => edit({ ...recipient, name: e.target.value }, "name")} /></label><FieldError id="name-error" text={fieldErrors.name && m.orders.recipient.name} /></div>
          <div><label className="field-label">{m.checkout.phone}<input name="phone" className={fieldClass("phone")} type="tel" inputMode="tel" autoComplete="shipping tel" required placeholder="0912 345 678" value={recipient.phone} aria-invalid={!!fieldErrors.phone} aria-describedby={fieldErrors.phone ? "phone-error" : undefined} onChange={(e) => edit({ ...recipient, phone: e.target.value }, "phone")} /></label><FieldError id="phone-error" text={fieldErrors.phone && m.orders.recipient.phone} /></div>
          <AddressFields idPrefix="checkout" value={recipient} errors={fieldErrors} units={units} onChange={(place, field) => edit({ ...recipient, ...place }, field)} />
          {book !== null && !choice && (book.length < ADDRESS_LIMIT
            ? <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="keepAddress" checked={keep} onChange={(e) => setKeep(e.target.checked)} />{m.checkout.saveToBook}</label>
            : <p className="text-sm text-muted">{m.checkout.bookFull(ADDRESS_LIMIT)}</p>)}
          <label className="field-label">{m.checkout.payment}<select name="paymentMethod" className="field"><option value="COD">{m.checkout.cod}</option><option value="PAYOS">{m.checkout.payos}</option><option value="SIMULATED">{m.checkout.simulated}</option></select></label>
          <label className="field-label">{m.checkout.note}<textarea name="note" className="field" rows={2} maxLength={1000} /></label>
        </fieldset>
        {quote && <button className="btn-primary w-full" disabled={busy || !!pending || needsVerification(session.user)}>{busy ? m.checkout.sending : m.checkout.place(formatMoney(quote.totalAmount, locale))}</button>}
        {quote && <p className="text-xs text-muted">{m.checkoutPolicies.before}<Link href="/policies" target="_blank" className="text-link">{m.checkoutPolicies.link}</Link>{m.checkoutPolicies.after}</p>}
      </form>
      {notice && <p role="status" className="alert-info mt-4">{notice.say(m)}</p>}
      {error && <p role="alert" className="alert-error mt-4">{error.say(m)}</p>}
    </section>
    <section className="panel h-fit lg:sticky lg:top-44" aria-label={m.checkout.cartAria}>
      <h2 className="text-2xl font-bold">{m.checkout.cart}</h2>
      {!cart.length && !quote && <p className="mt-6 text-ink-soft">{m.checkout.empty} <Link href="/products" className="text-link">{m.checkout.browse}</Link></p>}
      {quote ? <QuoteSummary quote={quote} quoted /> : !!cart.length && <ul className="mt-4 divide-y divide-rule">{cart.map((item, index) => {
        const product = products[item.productId];
        return <li key={item.productId} className="flex items-center gap-4 py-3">
          <span className="h-14 w-14 shrink-0 overflow-hidden rounded-md bg-plate">{product && <ProductVisual image={product.images[0]} name={product.name} size={112} />}</span>
          <span className="min-w-0 flex-1 text-sm"><span className="block truncate font-medium text-ink">{product?.name ?? m.checkout.line(index + 1)}</span>{product && <span className="block tabular-nums text-muted">{formatVND(product.priceAmount, locale)}</span>}</span>
          <input aria-label={m.checkout.lineQuantity(index + 1)} type="number" min={1} max={999} className="field mt-0 w-20 tabular-nums" value={item.quantity} disabled={busy || !!pending} onChange={(e) => changeQuantity(item, Number(e.target.value))} />
        </li>;
      })}</ul>}
      {!!cart.length && <CouponBox applied={coupon} discount={quote?.couponCode ? quote.discountAmount : null} text={couponText} problem={couponProblem?.say(m) ?? null} disabled={busy || !!pending} onText={(value) => { setCouponText(value); setCouponProblem(null); }} onApply={applyCoupon} onRemove={removeCoupon} />}
      {!!cart.length && <button className="btn-secondary mt-5 w-full" disabled={busy || !!pending} onClick={() => void getQuote()}>{quote ? m.checkout.requote : m.checkout.quote}</button>}
      <p className="mt-5 text-sm leading-6 text-muted">{m.checkout.disclaimer}</p>
    </section>
  </div>;
}
type CouponBoxProps = { applied: string | null; discount: string | null; text: string; problem: string | null; disabled: boolean; onText: (value: string) => void; onApply: (event: FormEvent<HTMLFormElement>) => void; onRemove: () => void };
function CouponBox({ applied, discount, text, problem, disabled, onText, onApply, onRemove }: CouponBoxProps) {
  const m = useMessages();
  const locale = useLocale();
  const t = m.checkout.coupon;
  return <div className="mt-5 border-t border-rule pt-4">
    {applied ? <div role="status" className="flex items-center justify-between gap-3 rounded-lg border border-ok/40 bg-ok/10 px-3 py-2 text-sm">
      <span>{t.applied(applied, discount ? formatMoney(discount, locale) : null)}</span>
      <button type="button" className="text-link shrink-0" disabled={disabled} onClick={onRemove}>{t.remove}</button>
    </div> : <form onSubmit={onApply} noValidate>
      <label className="field-label" htmlFor="coupon-code">{t.label}</label>
      <div className="mt-1 flex gap-2">
        <input id="coupon-code" name="couponCode" className="field mt-0 flex-1 font-mono uppercase" autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={64} placeholder={t.placeholder} value={text} disabled={disabled} aria-invalid={!!problem} aria-describedby={problem ? "coupon-problem" : undefined} onChange={(e) => onText(e.target.value)} />
        <button className="btn-secondary shrink-0" disabled={disabled || !text.trim()}>{t.apply}</button>
      </div>
    </form>}
    {problem && <p id="coupon-problem" role="alert" className="mt-2 text-sm text-bad">{problem}</p>}
  </div>;
}
function FieldError({ id, text }: { id: string; text?: string }) {
  return text ? <p id={id} className="mt-1 text-sm text-bad">{text}</p> : null;
}
export function QuoteSummary({ quote, quoted = false }: { quote: Pick<Quote, "items" | "subtotalAmount" | "shippingFeeAmount" | "totalAmount" | "discountAmount" | "couponCode"> & Partial<Pick<Quote, "shippingZone" | "freeShippingMinSubtotalAmount">>; quoted?: boolean }) {
  const m = useMessages();
  const locale = useLocale();
  const money = (amount: string) => formatMoney(amount, locale);
  const t = m.orders.ship;
  // A quote says how the fee was set; an order shows only what it was.
  const zone = !quoted ? null : quote.shippingZone ? t.zones[quote.shippingZone] : t.estimate;
  const fee = quote.shippingFeeAmount === "0" ? t.free : money(quote.shippingFeeAmount);
  const gap = quoted ? freeShippingGap({ subtotalAmount: quote.subtotalAmount, freeShippingMinSubtotalAmount: quote.freeShippingMinSubtotalAmount ?? null }) : null;
  return <div className="mt-5">
    <ul className="divide-y divide-rule">{quote.items.map((item) => <li key={item.productId} className="flex justify-between gap-4 py-4"><div><p className="font-medium">{item.name}</p><p className="mt-1 text-sm text-muted">{item.quantity} × {money(item.unitPriceAmount)}</p></div><span className="whitespace-nowrap text-sm">{money(item.lineTotalAmount)}</span></li>)}</ul>
    <dl className="space-y-3 border-t border-rule pt-4 text-sm tabular-nums"><div className="flex justify-between"><dt>{m.orders.subtotal}</dt><dd>{money(quote.subtotalAmount)}</dd></div>{quote.couponCode && <div className="flex justify-between text-ok"><dt>{m.orders.discount(quote.couponCode)}</dt><dd>−{money(quote.discountAmount)}</dd></div>}<div className="flex justify-between"><dt>{m.orders.shippingFee}{zone && quote.shippingFeeAmount !== "0" && <span className="text-muted"> ({zone})</span>}</dt><dd className={quote.shippingFeeAmount === "0" ? "text-ok" : undefined}>{fee}</dd></div><div className="flex justify-between font-display text-xl font-bold"><dt>{m.orders.total}</dt><dd>{money(quote.totalAmount)}</dd></div></dl>
    {quoted && !quote.shippingZone && <p className="mt-3 text-xs text-muted">{t.pickProvince}</p>}
    {gap ? <p className="mt-3 text-sm text-ink-soft">{t.freeGap(money(gap))}</p> : quoted && quote.freeShippingMinSubtotalAmount != null && quote.shippingFeeAmount === "0" && <p className="mt-3 text-sm text-ok">{t.freeReached}</p>}
  </div>;
}
