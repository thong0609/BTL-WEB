"use client";

import Link from "next/link";
import { ConnectionCheck } from "@/components/connection-check";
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
          <div className="space-y-8">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {AREAS.map((area) => (
                <Link key={area.href} href={area.href} className="panel transition hover:border-teal-300 hover:shadow-md">
                  <p className="font-semibold text-slate-900">{m.admin.areas[area.key].title}</p>
                  <p className="mt-1 text-sm text-slate-500">{m.admin.areas[area.key].text}</p>
                </Link>
              ))}
            </div>
            <section className="panel">
              <h2 className="text-lg font-semibold">{m.admin.connection.title}</h2>
              <p className="mt-1 text-sm text-slate-500">Web → API Gateway → Catalog Service.</p>
              <div className="mt-4"><ConnectionCheck /></div>
            </section>
          </div>
        )}
      </SessionGate>
    </main>
  );
}
