"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchPayment, type Payment } from "@/lib/payments";
import { awaitingTransfer, formatMoney, isUuid, orderGet, parseOrder, userError, type Order } from "@/lib/orders";
import { useLocale, useMessages } from "@/i18n/client";
import { formatDateTime } from "@/i18n/format";
import { SessionGate, type Session } from "./order-session";
import { PayOsQr } from "./payos-qr";

/** How often the page asks whether the transfer has arrived. */
const POLL_MS = 4000;

export function OrderPayOs({ id }: { id: string }) {
  const m = useMessages();
  if (!isUuid(id)) return <p role="alert" className="alert-error">{m.orderDetail.invalidId}</p>;
  return <SessionGate>{(session) => <PayPanel session={session} orderId={id} />}</SessionGate>;
}

function PayPanel({ session, orderId }: { session: Session; orderId: string }) {
  const m = useMessages();
  const locale = useLocale();
  const [order, setOrder] = useState<Order | null>(null);
  const [payment, setPayment] = useState<Payment | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      let poll = false;
      try {
        const next = await orderGet(`/orders/${orderId}`, session.request, parseOrder, controller.signal);
        if (next.id !== orderId || next.customerId !== session.user.id) throw new Error("Invalid order reference");
        poll = awaitingTransfer(next);
        let pay: Payment | null = null;
        if (poll && next.paymentId) {
          pay = await fetchPayment(next.paymentId, session.request, controller.signal);
          if (pay.orderId !== orderId) throw new Error("Invalid payment reference");
        }
        if (controller.signal.aborted) return;
        setOrder(next);
        setPayment(pay);
        setError(null);
      } catch (e) {
        if (controller.signal.aborted) return;
        setError(e);
        poll = true;
      }
      if (poll && !controller.signal.aborted) timer = setTimeout(() => setTick((n) => n + 1), POLL_MS);
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [orderId, session.request, session.user.id, tick]);

  const checkout = payment?.payos ?? null;
  const waiting = order !== null && awaitingTransfer(order);

  return (
    <div className="mx-auto max-w-lg space-y-6">
      <Link href={`/orders/${orderId}`} className="text-sm underline">{m.pay.back}</Link>
      {error !== null && <p role="alert" className="alert-error">{userError(error, m)}</p>}
      {!order && error === null && <p role="status">{m.pay.loading}</p>}
      {order && (
        <section className="panel">
          <p className="text-sm text-ink-soft">{m.pay.summary(order.orderNumber, formatMoney(order.totalAmount, locale))}</p>
          {order.paymentMethod !== "PAYOS" && <p className="mt-4 text-sm">{m.pay.notPayos}</p>}
          {order.paymentMethod === "PAYOS" && order.status === "AWAITING_CONFIRMATION" && <p className="alert-info mt-4" role="status">{m.pay.paid}</p>}
          {order.paymentMethod === "PAYOS" && !waiting && order.status !== "AWAITING_CONFIRMATION" && <p className="mt-4 text-sm">{m.pay.changed}</p>}
          {waiting && !checkout && <p className="mt-4 text-sm" role="status">{m.pay.preparing}</p>}
          {waiting && checkout && (
            <div className="mt-6 space-y-4">
              <p className="text-sm">{m.pay.scan}</p>
              {checkout.qrCode && <PayOsQr value={checkout.qrCode} label={m.pay.qrAlt} />}
              <a href={checkout.checkoutUrl} target="_blank" rel="noopener noreferrer" className="btn-primary block w-full text-center">{m.pay.open}</a>
              {checkout.expiresAt && <p className="text-xs text-muted">{m.pay.expires(formatDateTime(checkout.expiresAt, locale))}</p>}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
