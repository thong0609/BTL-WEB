import type { Metadata } from "next";
import { OrderDetail } from "@/components/order-detail";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).orderDetail.title };
}

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, m] = await Promise.all([params, getMessages()]);
  return <main className="page-main"><h1 className="page-title">{m.orderDetail.title}</h1><OrderDetail id={id} /></main>;
}
