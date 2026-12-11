import type { Metadata } from "next";
import { Be_Vietnam_Pro, Bricolage_Grotesque } from "next/font/google";
import { AuthProvider } from "@/lib/auth/provider";
import { OrderSessionProvider } from "@/components/order-session";
import { SiteFooter } from "@/components/shop/site-footer";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";
import "./globals.css";

// Both families are drawn for Vietnamese: the stacked diacritics stay clear at every size.
const heading = Bricolage_Grotesque({
  subsets: ["latin", "vietnamese"],
  axes: ["opsz", "wdth"],
  variable: "--font-heading",
  display: "swap",
});
const body = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-body",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: `${SITE_NAME} – ${SITE_TAGLINE}`, template: `%s | ${SITE_NAME}` },
  description: "Mua chuột, bàn phím, tai nghe, màn hình và phụ kiện máy tính; đặt hàng và theo dõi đơn trực tuyến.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" className={`${heading.variable} ${body.variable}`}>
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
