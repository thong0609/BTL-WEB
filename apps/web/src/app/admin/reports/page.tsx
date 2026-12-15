import type { Metadata } from "next";
import { RevenueReportView } from "@/components/admin/revenue-report";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.reports.title };
}

export default async function AdminReportsPage() {
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title mb-2">{m.admin.reports.title}</h1>
    <p className="mb-8 max-w-3xl text-sm leading-6 text-ink-soft">{m.admin.reports.lead}</p>
    <RevenueReportView />
  </main>;
}
