import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth/provider";
import { OrderSessionProvider } from "@/components/order-session";
import "./globals.css";

export const metadata: Metadata = {
  title: "Commerce | Đơn hàng",
  description: "Đặt hàng và theo dõi đơn hàng của cửa hàng.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body>
        <AuthProvider>
          <OrderSessionProvider>{children}</OrderSessionProvider>
        </AuthProvider>
      </body>
    </html>
  );
}