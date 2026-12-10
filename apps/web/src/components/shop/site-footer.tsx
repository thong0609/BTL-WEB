import Link from "next/link";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-4">
        <div className="md:col-span-2">
          <p className="text-lg font-bold text-slate-900">{SITE_NAME}</p>
          <p className="mt-1 text-sm text-slate-500">{SITE_TAGLINE}</p>
          <p className="mt-4 max-w-sm text-sm leading-6 text-slate-500">
            Chuột, bàn phím, tai nghe, màn hình và phụ kiện cho góc làm việc của bạn.
          </p>
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-900">Mua sắm</p>
          <ul className="mt-3 space-y-2 text-sm text-slate-500">
            <li><Link href="/products" className="hover:text-teal-700">Tất cả sản phẩm</Link></li>
            <li><Link href="/checkout" className="hover:text-teal-700">Giỏ hàng</Link></li>
            <li><Link href="/orders" className="hover:text-teal-700">Theo dõi đơn hàng</Link></li>
          </ul>
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-900">Hỗ trợ</p>
          <ul className="mt-3 space-y-2 text-sm text-slate-500">
            <li>Thanh toán khi nhận hàng (COD)</li>
            <li>Phí giao hàng đồng giá</li>
            <li>Theo dõi trạng thái đơn trực tuyến</li>
          </ul>
        </div>
      </div>
      <div className="border-t border-slate-100 py-5 text-center text-xs text-slate-400">
        © {new Date().getFullYear()} {SITE_NAME}. BTL-WEB.
      </div>
    </footer>
  );
}
