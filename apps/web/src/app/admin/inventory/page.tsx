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
  searchParams: Promise<{ preview?: string; filter?: string }>;
}) {
  const params = await searchParams;
  const filter = params.filter === "low" ? "low" : "all";
  // The key starts the dashboard afresh when only the filter in the address changes.
  return <InventoryDashboard key={filter} initialPreview={params.preview === "1"} initialFilter={filter} />;
}
