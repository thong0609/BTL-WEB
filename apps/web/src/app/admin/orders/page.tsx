import type { Metadata } from "next";
import { OrderList } from "@/components/order-list";
import { ORDER_STATUSES } from "@/lib/orders";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.ordersTitle };
}

export default async function AdminOrdersPage({ searchParams }: { searchParams: Promise<{ status?: string; attention?: string }> }) {
  const m = await getMessages();
  const params = await searchParams;
  const status = ORDER_STATUSES.find((value) => value === params.status) ?? "";
  const attention = params.attention === "1";
  // The overview links here with a filter; the key starts the list afresh when it changes.
  return <main className="page-main"><h1 className="page-title">{m.admin.ordersTitle}</h1><OrderList key={`${status}:${attention}`} admin initialStatus={status} initialAttention={attention} /></main>;
}
