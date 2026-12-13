import Link from "next/link";

export default function PayOsCancelPage() {
  return (
    <main className="order-page mx-auto max-w-lg">
      <section className="order-card">
        <h1 className="text-xl font-semibold">Đã hủy thanh toán trên payOS</h1>
        <p className="mt-4 text-sm text-slate-600">
          Đơn vẫn có thể thanh toán lại từ trang thanh toán của đơn hàng.
        </p>
        <Link href="/orders" className="order-button mt-6 inline-block">
          Quay lại đơn hàng
        </Link>
      </section>
    </main>
  );
}