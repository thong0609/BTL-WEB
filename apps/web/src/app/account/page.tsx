import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { AccountView } from "@/components/auth/account-view";
import { RequireAuth } from "@/components/auth/require-auth";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).account.title };
}

export default function AccountPage() {
  return (
    <RequireAuth>
      <AccountView />
    </RequireAuth>
  );
}
