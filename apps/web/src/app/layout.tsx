import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth/provider";
import { OrderSessionProvider } from "@/components/order-session";
import { SiteFooter } from "@/components/shop/site-footer";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: `${SITE_NAME} – ${SITE_TAGLINE}`, template: `%s | ${SITE_NAME}` },
  description: "Mua chuột, bàn phím, tai nghe, màn hình và phụ kiện máy tính; đặt hàng và theo dõi đơn trực tuyến.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <OrderSessionProvider>
            <div className="flex-1">{children}</div>
          </OrderSessionProvider>
          <SiteFooter />
        </AuthProvider>
      </body>
    </html>
  );
}