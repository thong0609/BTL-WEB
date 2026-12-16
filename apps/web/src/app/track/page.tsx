import type { Metadata } from "next";
import { OrderTrack } from "@/components/order-track";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  // The page itself holds nothing; what it finds belongs to one customer.
  return { title: (await getMessages()).track.title, robots: { index: false } };
}

export default async function TrackPage() {
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title mb-2">{m.track.title}</h1>
    <p className="mb-8 max-w-2xl text-sm leading-6 text-ink-soft">{m.track.lead}</p>
    <OrderTrack />
  </main>;
}
