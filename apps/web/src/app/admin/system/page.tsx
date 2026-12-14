"use client";

import { ConnectionCheck } from "@/components/connection-check";
import { SessionGate } from "@/components/order-session";
import { useMessages } from "@/i18n/client";

export default function AdminSystemPage() {
  const m = useMessages();
  return (
    <main className="page-main">
      <h1 className="page-title">{m.admin.system.title}</h1>
      <SessionGate admin>
        {() => (
          <section className="panel">
            <h2 className="text-lg font-semibold">{m.admin.connection.title}</h2>
            <p className="mt-1 text-sm text-ink-soft">{m.admin.system.lead}</p>
            <p className="mt-1 text-sm text-muted">Web → API Gateway → Catalog Service.</p>
            <div className="mt-4"><ConnectionCheck /></div>
          </section>
        )}
      </SessionGate>
    </main>
  );
}
