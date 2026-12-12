import type { Metadata } from "next";
import { OrderList } from "@/components/order-list";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).orderList.title };
}

export default async function OrdersPage() {
  const m = await getMessages();
  return <main className="page-main"><h1 className="page-title">{m.orderList.title}</h1><OrderList /></main>;
}
