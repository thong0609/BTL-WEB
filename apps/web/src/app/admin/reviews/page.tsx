import type { Metadata } from "next";
import { ReviewAdmin } from "@/components/admin/review-admin";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.reviews.title };
}

export default async function AdminReviewsPage() {
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title mb-2">{m.admin.reviews.title}</h1>
    <p className="mb-8 max-w-3xl text-sm leading-6 text-ink-soft">{m.admin.reviews.lead}</p>
    <ReviewAdmin />
  </main>;
}
