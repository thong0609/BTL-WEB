import type { Metadata } from "next";
import { AccountView } from "@/components/auth/account-view";
import { RequireAuth } from "@/components/auth/require-auth";

export const metadata: Metadata = { title: "Tài khoản | Commerce" };

export default function AccountPage() {
  return (
    <RequireAuth>
      <AccountView />
    </RequireAuth>
  );
}
