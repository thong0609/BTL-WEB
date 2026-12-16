import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getLocale, getMessages } from "@/i18n/server";
import { formatDate } from "@/i18n/format";
import { POLICIES, POLICY_SLUGS, POLICY_VERSION, isPolicySlug } from "@/i18n/messages/policies";
import { siteOrigin } from "@/lib/seo";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  if (!isPolicySlug(slug)) return { title: (await getMessages()).policies.notFound, robots: { index: false } };
  const policy = POLICIES[await getLocale()][slug];
  return { title: policy.title, description: policy.summary, alternates: { canonical: new URL(`/policies/${slug}`, siteOrigin()).toString() } };
}

/** One of the shop's policies (DEC-35). */
export default async function PolicyPage({ params }: Props) {
  const { slug } = await params;
  if (!isPolicySlug(slug)) notFound();
  const locale = await getLocale();
  const m = await getMessages();
  const policy = POLICIES[locale][slug];
  return <main className="page-main">
    <div className="grid gap-10 lg:grid-cols-[14rem_1fr]">
      <nav aria-label={m.policies.title} className="text-sm">
        <ul className="space-y-1 lg:sticky lg:top-6">
          {POLICY_SLUGS.map((other) => <li key={other}><Link href={`/policies/${other}`} aria-current={other === slug ? "page" : undefined} className={`block rounded-md px-3 py-2 ${other === slug ? "bg-cobalt-wash font-semibold text-cobalt" : "text-ink-soft hover:text-cobalt"}`}>{POLICIES[locale][other].title}</Link></li>)}
        </ul>
      </nav>
      <article className="max-w-3xl">
        <h1 className="page-title">{policy.title}</h1>
        <p className="mt-2 text-sm text-muted">{m.policies.updated(formatDate(POLICY_VERSION, locale))}</p>
        <p className="mt-4 leading-7 text-ink-soft">{policy.summary}</p>
        {policy.sections.map((section) => <section key={section.heading} className="mt-8">
          <h2 className="text-xl font-semibold">{section.heading}</h2>
          {section.body.map((paragraph) => <p key={paragraph} className="mt-3 leading-7">{paragraph}</p>)}
        </section>)}
      </article>
    </div>
  </main>;
}
