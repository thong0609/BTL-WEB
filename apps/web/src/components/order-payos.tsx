"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchPayment, type Payment } from "@/lib/payments";
import { formatMoney, isUuid, orderGet, parseOrder, userError, type Order } from "@/lib/orders";
import { SessionGate, type Session } from "./order-session";

export function OrderPayOs({ id }: { id: string }) {
  if (!isUuid(id)) return <p role="alert" className="order-card">Mã đơn không hợp lệ.</p>;
  return <SessionGate>{(session) => <PayPanel session={session} orderId={id} />}</SessionGate>;
}

function PayPanel({ session, orderId }: { session: Session; orderId: string }) {
  const [order, setOrder] = useState<Order | null>(null);
  const [payment, setPayment] = useState<Payment | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      let poll = false;
      try {
        const next = await orderGet(`/orders/${orderId}`, session.request, parseOrder, controller.signal);
        if (next.id !== orderId || next.customerId !== session.user.id) {
          throw new Error("Invalid order reference");
        }
        if (!controller.signal.aborted) {
          setOrder(next);
          setError("");
          poll =
            next.paymentMethod === "PAYOS" &&
            next.status === "PROCESSING" &&
            next.paymentStatus === "PENDING";
          if (next.paymentMethod === "PAYOS" && next.paymentId && next.paymentStatus === "PENDING") {
            const pay = await fetchPayment(next.paymentId, session.request);
            if (pay.orderId !== orderId) throw new Error("Invalid payment reference");
            if (!controller.signal.aborted) setPayment(pay);
          } else if (next.paymentStatus === "SUCCEEDED" || next.status === "AWAITING_CONFIRMATION") {
            setPayment(null);
          }
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(userError(e));
      } finally {
        if (!controller.signal.aborted && poll) {
          timer = setTimeout(() => setTick((n) => n + 1), 4000);
        }
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [orderId, session.request, session.user.id, tick]);

  const checkout = payment?.payos?.checkoutUrl;
  const waitingLink = order?.paymentMethod === "PAYOS" && order.status === "PROCESSING" && !checkout;

  return (
    <div className="mx-auto max-w-lg space-y-6">
      <Link href={`/orders/${orderId}`} className="text-sm text-teal-800 underline">
        ← Chi tiết đơn hàng
      </Link>
      {error && <p role="alert" className="order-error">{error}</p>}
      {!order && !error && <p role="status">Đang tải đơn hàng…</p>}
      {order && (
        <section className="order-card">
          <h1 className="text-xl font-semibold">Thanh toán payOS</h1>
          <p className="mt-2 text-sm text-slate-600">
            Đơn {order.orderNumber} · {formatMoney(order.totalAmount)}
          </p>
          {order.paymentMethod !== "PAYOS" && (
            <p className="mt-4 text-sm">Đơn này không dùng payOS.</p>
          )}
          {order.paymentMethod === "PAYOS" && order.status !== "PROCESSING" && order.status !== "AWAITING_CONFIRMATION" && (
            <p className="mt-4 text-sm">Trạng thái đơn đã thay đổi. Xem chi tiết để biết bước tiếp theo.</p>
          )}
          {order.status === "AWAITING_CONFIRMATION" && (
            <p className="mt-4 rounded-lg bg-teal-50 p-4 text-sm text-teal-900" role="status">
              Thanh toán đã ghi nhận. Đơn đang chờ cửa hàng xác nhận.
            </p>
          )}
          {waitingLink && (
            <p className="mt-4 text-sm" role="status">
              Đang tạo link thanh toán… Trang sẽ tự cập nhật trong giây lát.
            </p>
          )}
          {checkout && order.paymentStatus === "PENDING" && (
            <div className="mt-6 space-y-4">
              <p className="text-sm">Quét mã hoặc mở cổng payOS để chuyển khoản. Sau khi thành công, trạng thái cập nhật trong vài giây.</p>
              {payment?.payos?.qrCode && (
                <img
                  src={payment.payos.qrCode.startsWith("data:") ? payment.payos.qrCode : `data:image/png;base64,${payment.payos.qrCode}`}
                  alt="Mã QR thanh toán payOS"
                  className="mx-auto max-w-[240px] rounded-lg border border-slate-200"
                />
              )}
              <a href={checkout} target="_blank" rel="noopener noreferrer" className="order-button block w-full text-center">
                Mở trang thanh toán payOS
              </a>
            </div>
          )}
        </section>
      )}
    </div>
  );
}