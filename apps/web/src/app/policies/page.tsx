import type { Metadata } from "next";
import Link from "next/link";
import { getLocale, getMessages } from "@/i18n/server";
import { POLICIES, POLICY_SLUGS } from "@/i18n/messages/policies";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).policies.title };
}

/** The list of the shop's policies (DEC-35). */
export default async function PoliciesPage() {
  const locale = await getLocale();
  const m = await getMessages();
  return <main className="page-main">
    <h1 className="page-title">{m.policies.title}</h1>
    <ul className="mt-8 grid gap-4 sm:grid-cols-2">
      {POLICY_SLUGS.map((slug) => <li key={slug}><Link href={`/policies/${slug}`} className="panel block h-full hover:border-cobalt">
        <h2 className="text-lg font-semibold">{POLICIES[locale][slug].title}</h2>
        <p className="mt-2 text-sm text-ink-soft">{POLICIES[locale][slug].summary}</p>
      </Link></li>)}
    </ul>
  </main>;
}
