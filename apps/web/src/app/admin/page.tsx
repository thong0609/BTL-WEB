"use client";

import Link from "next/link";
import { ConnectionCheck } from "@/components/connection-check";
import { SessionGate } from "@/components/order-session";

const AREAS = [
  { href: "/admin/orders", title: "Đơn hàng", text: "Xác nhận, giao, hoàn tất hoặc hủy đơn." },
  { href: "/admin/products", title: "Sản phẩm", text: "Tạo, sửa giá và thông số, ảnh, trạng thái bán." },
  { href: "/admin/categories", title: "Danh mục", text: "Thêm, sửa, ẩn hoặc hiện danh mục." },
  { href: "/admin/inventory", title: "Tồn kho", text: "Khởi tạo, điều chỉnh tồn và xem lịch sử." },
];

export default function AdminHomePage() {
  return (
    <main className="order-main">
      <h1 className="order-title">Quản trị cửa hàng</h1>
      <SessionGate admin>
        {() => (
          <div className="space-y-8">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {AREAS.map((area) => (
                <Link key={area.href} href={area.href} className="order-card transition hover:border-teal-300 hover:shadow-md">
                  <p className="font-semibold text-slate-900">{area.title}</p>
                  <p className="mt-1 text-sm text-slate-500">{area.text}</p>
                </Link>
              ))}
            </div>
            <section className="order-card">
              <h2 className="text-lg font-semibold">Kiểm tra kết nối hệ thống</h2>
              <p className="mt-1 text-sm text-slate-500">Web → API Gateway → Catalog Service.</p>
              <div className="mt-4"><ConnectionCheck /></div>
            </section>
          </div>
        )}
      </SessionGate>
    </main>
  );
}
