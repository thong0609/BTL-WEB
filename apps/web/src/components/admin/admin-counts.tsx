"use client";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useAuth } from "@/lib/auth/provider";
import { createInventoryApi } from "@/lib/inventory";
import { orderGet, parseStatusCounts, type OrderStatusCounts } from "@/lib/orders";

export type Outcome<T> = { ok: true; value: T } | { ok: false; error: unknown };
export type AdminCounts = {
  orders?: Outcome<OrderStatusCounts>;
  lowStock?: Outcome<number>;
  updatedAt?: Date;
  loading: boolean;
  refresh: () => void;
};

const CountsContext = createContext<AdminCounts | null>(null);

function settle<T>(promise: Promise<T>): Promise<Outcome<T>> {
  return promise.then(
    (value) => ({ ok: true as const, value }),
    (error: unknown) => ({ ok: false as const, error }),
  );
}

/**
 * The figures the admin area shows in more than one place: the sidebar badges and the overview.
 * They are read again on every move between admin pages, so a badge drops as soon as an order is
 * confirmed. Orders and stock are separate services: one failing leaves the other's figures.
 */
export function AdminCountsProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { authorizedRequest } = useAuth();
  const [tick, setTick] = useState(0);
  const key = `${pathname}:${tick}`;
  const [state, setState] = useState<{ key?: string; orders?: Outcome<OrderStatusCounts>; lowStock?: Outcome<number>; updatedAt?: Date }>({});

  useEffect(() => {
    const controller = new AbortController();
    const inventory = createInventoryApi(authorizedRequest);
    Promise.all([
      settle(orderGet("/admin/orders/summary", authorizedRequest, parseStatusCounts, controller.signal)),
      settle(inventory.list({ page: 1, pageSize: 1, lowStock: true }, controller.signal).then((page) => page.total)),
    ]).then(([orders, lowStock]) => {
      if (!controller.signal.aborted) setState({ key, orders, lowStock, updatedAt: new Date() });
    });
    return () => controller.abort();
  }, [key, authorizedRequest]);

  const refresh = useCallback(() => setTick((n) => n + 1), []);
  const value = useMemo<AdminCounts>(
    () => ({ orders: state.orders, lowStock: state.lowStock, updatedAt: state.updatedAt, loading: state.key !== key, refresh }),
    [state, key, refresh],
  );
  return <CountsContext.Provider value={value}>{children}</CountsContext.Provider>;
}

/** The admin figures, or null outside the admin shell (or for someone who is not an admin). */
export function useAdminCounts(): AdminCounts | null {
  return useContext(CountsContext);
}
