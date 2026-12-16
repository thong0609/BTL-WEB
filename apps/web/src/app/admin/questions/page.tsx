import type { Metadata } from "next";
import { QuestionAdmin } from "@/components/admin/question-admin";
import { getMessages } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).admin.questions.title };
}

export default async function AdminQuestionsPage() {
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title mb-2">{m.admin.questions.title}</h1>
    <p className="mb-8 max-w-3xl text-sm leading-6 text-ink-soft">{m.admin.questions.lead}</p>
    <QuestionAdmin />
  </main>;
}
