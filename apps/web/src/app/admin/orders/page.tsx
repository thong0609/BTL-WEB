import type { Metadata } from "next";
import { OrderList } from "@/components/order-list";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.ordersTitle };
}

export default async function AdminOrdersPage() {
  const m = await getMessages();
  return <main className="page-main"><h1 className="page-title">{m.admin.ordersTitle}</h1><OrderList admin /></main>;
}
