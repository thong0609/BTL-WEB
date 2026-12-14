"use client";

import Link from "next/link";
import { SessionGate } from "@/components/order-session";
import { useMessages } from "@/i18n/client";

const AREAS = [
  { href: "/admin/orders", key: "orders" },
  { href: "/admin/products", key: "products" },
  { href: "/admin/categories", key: "categories" },
  { href: "/admin/inventory", key: "inventory" },
] as const;

export default function AdminHomePage() {
  const m = useMessages();
  return (
    <main className="page-main">
      <h1 className="page-title">{m.admin.title}</h1>
      <SessionGate admin>
        {() => (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {AREAS.map((area) => (
              <Link key={area.href} href={area.href} className="panel transition hover:border-key-edge hover:shadow-md">
                <p className="font-semibold text-ink">{m.admin.areas[area.key].title}</p>
                <p className="mt-1 text-sm text-ink-soft">{m.admin.areas[area.key].text}</p>
              </Link>
            ))}
          </div>
        )}
      </SessionGate>
    </main>
  );
}
