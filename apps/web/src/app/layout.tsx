import type { Metadata } from "next";
import { Be_Vietnam_Pro, Bricolage_Grotesque } from "next/font/google";
import { AuthProvider } from "@/lib/auth/provider";
import { OrderSessionProvider } from "@/components/order-session";
import { ChatButtons } from "@/components/shop/chat-buttons";
import { SiteFooter } from "@/components/shop/site-footer";
import { StoreOnly } from "@/components/shop/store-only";
import { LocaleProvider } from "@/i18n/client";
import { getLocale, getMessages } from "@/i18n/server";
import { chatLinks } from "@/lib/chat";
import { siteOrigin } from "@/lib/seo";
import { SITE_NAME } from "@/lib/site";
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

export async function generateMetadata(): Promise<Metadata> {
  const m = await getMessages();
  const locale = await getLocale();
  return {
    metadataBase: new URL(siteOrigin()),
    title: { default: `${SITE_NAME} – ${m.meta.tagline}`, template: `%s | ${SITE_NAME}` },
    description: m.meta.description,
    openGraph: { type: "website", siteName: SITE_NAME, locale: locale === "vi" ? "vi_VN" : "en_US", title: `${SITE_NAME} – ${m.meta.tagline}`, description: m.meta.description },
  };
}

// The language comes from a cookie (or Accept-Language), so every page renders per request.
export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const locale = await getLocale();
  return (
    <html lang={locale} className={`${heading.variable} ${body.variable}`}>
      <body className="flex min-h-screen flex-col">
        <LocaleProvider locale={locale}>
          <AuthProvider>
            <OrderSessionProvider>
              <div className="flex-1">{children}</div>
            </OrderSessionProvider>
            <StoreOnly><SiteFooter /><ChatButtons {...chatLinks()} /></StoreOnly>
          </AuthProvider>
        </LocaleProvider>
      </body>
    </html>
  );
}
