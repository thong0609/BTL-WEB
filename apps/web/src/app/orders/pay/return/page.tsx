import type { Metadata } from "next";
import Link from "next/link";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).pay.returned.title };
}

/** payOS sends the customer here after paying; the webhook, not this page, records the payment. */
export default async function PayOsReturnPage() {
  const m = await getMessages();
  return (
    <main className="page-main mx-auto max-w-lg">
      <section className="panel">
        <h1 className="text-xl font-semibold">{m.pay.returned.title}</h1>
        <p className="mt-4 text-sm text-ink-soft">{m.pay.returned.text}</p>
        <Link href="/orders" className="btn-primary mt-6 inline-block">{m.pay.toOrders}</Link>
      </section>
    </main>
  );
}
