import Link from "next/link";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";

const link = "text-ink-soft hover:text-cobalt";

export function SiteFooter() {
  return (
    <footer className="mt-20 border-t border-rule bg-white text-sm">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[2fr_1fr_1fr]">
        <div>
          <p className="font-display text-lg font-bold text-ink">{SITE_NAME}</p>
          <p className="mt-2 max-w-xs leading-6 text-ink-soft">{SITE_TAGLINE}. Trả tiền khi nhận hàng, phí giao hàng đồng giá trên toàn quốc.</p>
        </div>
        <div>
          <h2 className="font-sans text-sm font-semibold tracking-normal text-ink">Mua sắm</h2>
          <ul className="mt-3 space-y-2">
            <li><Link href="/products" className={link}>Tất cả sản phẩm</Link></li>
            <li><Link href="/checkout" className={link}>Giỏ hàng</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="font-sans text-sm font-semibold tracking-normal text-ink">Tài khoản</h2>
          <ul className="mt-3 space-y-2">
            <li><Link href="/orders" className={link}>Đơn của tôi</Link></li>
            <li><Link href="/account" className={link}>Thông tin tài khoản</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-rule">
        <p className="mx-auto max-w-6xl px-4 py-5 text-xs text-muted sm:px-6">© {new Date().getFullYear()} {SITE_NAME}. Đồ án BTL-WEB.</p>
      </div>
    </footer>
  );
}
