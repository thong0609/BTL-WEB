import type { Metadata } from "next";
import { OrderPayOs } from "@/components/order-payos";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).pay.title };
}

export default async function OrderPayPage({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, m] = await Promise.all([params, getMessages()]);
  return <main className="page-main"><h1 className="page-title">{m.pay.title}</h1><OrderPayOs id={id} /></main>;
}
