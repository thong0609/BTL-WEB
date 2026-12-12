import type { Metadata } from "next";
import { OrderCheckout } from "@/components/order-checkout";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).checkout.title };
}

export default async function CheckoutPage() {
  const m = await getMessages();
  return <main className="page-main"><h1 className="page-title">{m.checkout.title}</h1><OrderCheckout /></main>;
}
