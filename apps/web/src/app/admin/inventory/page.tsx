import type { Metadata } from "next";
import { InventoryDashboard } from "@/components/inventory/dashboard";
import { getMessages } from "@/i18n/server";
import "./inventory.css";

export async function generateMetadata(): Promise<Metadata> {
  return { ...(await getMessages()).inventory.meta };
}

export default async function InventoryPage({
  searchParams,
}: {
  searchParams: Promise<{ preview?: string }>;
}) {
  const params = await searchParams;
  return <InventoryDashboard initialPreview={params.preview === "1"} />;
}
