"use client";

import type { ReactNode } from "react";
import { usePathname } from "next/navigation";
import { isAdminPath } from "@/components/order-session";

/** Store chrome (the footer) that the admin area, with its own layout, leaves out. */
export function StoreOnly({ children }: { children: ReactNode }) {
  return isAdminPath(usePathname()) ? null : <>{children}</>;
}
