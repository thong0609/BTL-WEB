import type { ReactNode } from "react";
import { AdminShell } from "@/components/admin/admin-shell";

/** Every /admin page shares the admin frame instead of the store's header and footer. */
export default function AdminLayout({ children }: { children: ReactNode }) {
  return <AdminShell>{children}</AdminShell>;
}
