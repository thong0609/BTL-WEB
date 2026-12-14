import type { Metadata } from "next";
import Link from "next/link";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).pay.cancelled.title };
}

/** payOS sends the customer here when they leave its page without paying. */
export default async function PayOsCancelPage() {
  const m = await getMessages();
  return (
    <main className="page-main mx-auto max-w-lg">
      <section className="panel">
        <h1 className="text-xl font-semibold">{m.pay.cancelled.title}</h1>
        <p className="mt-4 text-sm text-ink-soft">{m.pay.cancelled.text}</p>
        <Link href="/orders" className="btn-primary mt-6 inline-block">{m.pay.toOrders}</Link>
      </section>
    </main>
  );
}
