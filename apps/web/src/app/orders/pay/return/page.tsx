import Link from "next/link";

export default function PayOsReturnPage() {
  return (
    <main className="order-page mx-auto max-w-lg">
      <section className="order-card">
        <h1 className="text-xl font-semibold">Đã quay lại từ payOS</h1>
        <p className="mt-4 text-sm text-slate-600">
          Nếu bạn vừa thanh toán, hệ thống sẽ cập nhật sau vài giây qua webhook. Mở đơn hàng để xem trạng thái mới nhất.
        </p>
        <Link href="/orders" className="order-button mt-6 inline-block">
          Xem đơn của tôi
        </Link>
      </section>
    </main>
  );
}