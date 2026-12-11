"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { fetchProductDetail, formatVND, type Product } from "@/lib/catalog";
import { ProductVisual } from "./shop/product-visual";
import { ApiError } from "@/lib/api-client";
import { cartKey, mutate, readPending, saveCart, type PendingRequest } from "@/lib/order-intent";
import { createPayload, formatMoney, normalizeRecipient, object, orderPost, parseAccepted, parseCart, parseQuote, recipientErrors, serverRecipientErrors, userError, type CartItem, type CreateOrder, type Quote, type RecipientErrors, type RecipientField } from "@/lib/orders";
import { SessionGate, type Session } from "./order-session";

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
  const raw = useSyncExternalStore(subscribe, snapshot, () => "[]");
  const cart = browserCart(raw);
  const products = useCartProducts(cart.map((item) => item.productId));
  const [quote, setQuote] = useState<Quote | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [pending, setPending] = useState<PendingRequest | null>(null);
  const [fieldErrors, setFieldErrors] = useState<RecipientErrors>({});
  const active = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  function showFieldErrors(errors: RecipientErrors) {
    setFieldErrors(errors);
    const first = (["name", "phone", "address"] as RecipientField[]).find((f) => errors[f]);
    if (first) form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  }
  useEffect(() => {
    // Read after hydration; a reload can retry the exact saved body without retyping PII.
    Promise.resolve().then(() => {
      try { setPending(readPending(sessionStorage, session.user.id, "/orders")); }
      catch { setError("Không đọc được yêu cầu đang chờ. Hãy bật bộ nhớ phiên của trình duyệt để đặt hàng an toàn."); }
    });
  }, [session.user.id]);
  async function getQuote() {
    if (active.current || !cart.length) return;
    active.current = true; setBusy(true); setError(""); setNotice("");
    try { setQuote(await orderPost("/orders/quote", session.request, { items: cart }, parseQuote)); }
    catch (e) { setError(userError(e)); }
    finally { active.current = false; setBusy(false); }
  }
  async function send(body: unknown) {
    if (active.current) return;
    active.current = true; setBusy(true); setError(""); setNotice("");
    let accepted = false;
    try {
      const result = await mutate(sessionStorage, session.user.id, "/orders", body, (intent) => orderPost(intent.path, session.request, intent.body, parseAccepted, intent.key));
      accepted = true;
      setPending(null);
      try { saveCart([]); } catch { /* Accepted order remains navigable if storage becomes full. */ }
      router.push(`/orders/${result.orderId}`);
    } catch (e) {
      try { setPending(readPending(sessionStorage, session.user.id, "/orders")); } catch { /* Keep original error. */ }
      if (e instanceof ApiError && e.code === "PRICE_CHANGED") {
        try { const fresh = parseQuote(object(e.details).quote); setQuote(fresh); setNotice("Giá đã thay đổi. Kiểm tra bảng giá mới và bấm đặt hàng lần nữa nếu đồng ý."); }
        catch { setQuote(null); }
      }
      const named = serverRecipientErrors(e);
      if (Object.keys(named).length) { showFieldErrors(named); setError("Thông tin giao hàng chưa hợp lệ. Sửa các ô được đánh dấu rồi đặt hàng lại."); }
      else setError(userError(e));
    } finally {
      if (!accepted) { active.current = false; setBusy(false); }
    }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!quote || pending) return;
    const data = new FormData(event.currentTarget);
    // Checked here as well as by the browser: autofilled values skip minlength/pattern checks.
    const recipient = normalizeRecipient({ name: String(data.get("name") ?? ""), phone: String(data.get("phone") ?? ""), address: String(data.get("address") ?? "") });
    const invalid = recipientErrors(recipient);
    showFieldErrors(invalid);
    if (Object.keys(invalid).length) { setError(""); return; }
    const body: CreateOrder = createPayload(quote, recipient, data.get("paymentMethod") === "SIMULATED" ? "SIMULATED" : "COD", String(data.get("note")).trim());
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
    try { saveCart(cart.map((i) => i.productId === item.productId ? { ...i, quantity: value } : i)); setQuote(null); setNotice(""); }
    catch { setError("Không lưu được giỏ hàng trên trình duyệt."); }
  }
  return <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
    <section className="panel">
      <h2 className="text-2xl font-bold">Thông tin giao hàng</h2>
      <p className="mt-2 text-sm text-ink-soft">Đơn được kiểm tra giá và tồn kho trước khi xác nhận.</p>
      {pending && <div className="alert-info mt-5" role="status"><p>Yêu cầu đặt hàng trước chưa rõ kết quả. Gửi lại để kiểm tra; hệ thống giữ nguyên yêu cầu cũ.</p><button className="btn-primary mt-3" disabled={busy} onClick={() => void send(pending.body)}>Gửi lại yêu cầu đặt hàng</button></div>}
      <form ref={form} onSubmit={submit} noValidate className="mt-6 space-y-4">
        <fieldset disabled={busy || !!pending} className="space-y-4">
          <div><label className="field-label">Họ tên người nhận<input name="name" className={fieldClass("name")} autoComplete="shipping name" required maxLength={150} aria-invalid={!!fieldErrors.name} aria-describedby={fieldErrors.name ? "name-error" : undefined} onInput={() => clearField("name")} /></label><FieldError id="name-error" text={fieldErrors.name} /></div>
          <div><label className="field-label">Số điện thoại<input name="phone" className={fieldClass("phone")} type="tel" inputMode="tel" autoComplete="shipping tel" required placeholder="0912 345 678" aria-invalid={!!fieldErrors.phone} aria-describedby={fieldErrors.phone ? "phone-error" : undefined} onInput={() => clearField("phone")} /></label><FieldError id="phone-error" text={fieldErrors.phone} /></div>
          <div><label className="field-label">Địa chỉ giao hàng<textarea name="address" className={fieldClass("address")} autoComplete="shipping street-address" required minLength={10} maxLength={1000} rows={3} placeholder="Số nhà, đường, phường/xã, quận/huyện, tỉnh/thành" aria-invalid={!!fieldErrors.address} aria-describedby={fieldErrors.address ? "address-error" : "address-hint"} onInput={() => clearField("address")} /></label>{fieldErrors.address ? <FieldError id="address-error" text={fieldErrors.address} /> : <p id="address-hint" className="mt-1 text-xs text-muted">Tối thiểu 10 ký tự.</p>}</div>
          <label className="field-label">Thanh toán<select name="paymentMethod" className="field"><option value="COD">Trả tiền khi nhận hàng (COD)</option><option value="SIMULATED">Thanh toán mô phỏng</option></select></label>
          <label className="field-label">Ghi chú (không bắt buộc)<textarea name="note" className="field" rows={2} maxLength={1000} /></label>
        </fieldset>
        {quote && <button className="btn-primary w-full" disabled={busy || !!pending}>{busy ? "Đang gửi yêu cầu…" : `Đặt hàng · ${formatMoney(quote.totalAmount)}`}</button>}
      </form>
      {notice && <p role="status" className="alert-info mt-4">{notice}</p>}
      {error && <p role="alert" className="alert-error mt-4">{error}</p>}
    </section>
    <section className="panel h-fit" aria-label="Giỏ hàng và báo giá">
      <h2 className="text-2xl font-bold">Giỏ hàng</h2>
      {!cart.length && !quote && <p className="mt-6 text-ink-soft">Giỏ hàng đang trống. Hãy chọn sản phẩm ở cửa hàng rồi quay lại đây. <Link href="/products" className="text-link">Xem sản phẩm</Link></p>}
      {quote ? <QuoteSummary quote={quote} /> : !!cart.length && <ul className="mt-4 divide-y divide-rule">{cart.map((item, index) => {
        const product = products[item.productId];
        return <li key={item.productId} className="flex items-center gap-4 py-3">
          <span className="h-14 w-14 shrink-0 overflow-hidden rounded-md bg-plate">{product && <ProductVisual image={product.images[0]} name={product.name} size={112} />}</span>
          <span className="min-w-0 flex-1 text-sm"><span className="block truncate font-medium text-ink">{product?.name ?? `Sản phẩm ${index + 1}`}</span>{product && <span className="block tabular-nums text-muted">{formatVND(product.priceAmount)}</span>}</span>
          <input aria-label={`Số lượng sản phẩm ${index + 1}`} type="number" min={1} max={999} className="field mt-0 w-20 tabular-nums" value={item.quantity} disabled={busy || !!pending} onChange={(e) => changeQuantity(item, Number(e.target.value))} />
        </li>;
      })}</ul>}
      {!!cart.length && <button className="btn-secondary mt-5 w-full" disabled={busy || !!pending} onClick={() => void getQuote()}>{quote ? "Kiểm tra lại giá" : "Xem giá và phí giao hàng"}</button>}
      <p className="mt-5 text-sm leading-6 text-muted">Gửi yêu cầu chưa có nghĩa là đơn đã được xác nhận. Bạn có thể theo dõi kết quả ở trang chi tiết.</p>
    </section>
  </div>;
}
function FieldError({ id, text }: { id: string; text?: string }) {
  return text ? <p id={id} className="mt-1 text-sm text-bad">{text}</p> : null;
}
export function QuoteSummary({ quote }: { quote: Pick<Quote, "items" | "subtotalAmount" | "shippingFeeAmount" | "totalAmount"> }) {
  return <div className="mt-5">
    <ul className="divide-y divide-rule">{quote.items.map((item) => <li key={item.productId} className="flex justify-between gap-4 py-4"><div><p className="font-medium">{item.name}</p><p className="mt-1 text-sm text-muted">{item.quantity} × {formatMoney(item.unitPriceAmount)}</p></div><span className="whitespace-nowrap text-sm">{formatMoney(item.lineTotalAmount)}</span></li>)}</ul>
    <dl className="space-y-3 border-t border-rule pt-4 text-sm tabular-nums"><div className="flex justify-between"><dt>Tiền hàng</dt><dd>{formatMoney(quote.subtotalAmount)}</dd></div><div className="flex justify-between"><dt>Phí giao hàng</dt><dd>{formatMoney(quote.shippingFeeAmount)}</dd></div><div className="flex justify-between font-display text-xl font-bold"><dt>Tổng cộng</dt><dd>{formatMoney(quote.totalAmount)}</dd></div></dl>
  </div>;
}
