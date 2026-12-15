import Link from "next/link";
import { getMessages } from "@/i18n/server";

export async function generateMetadata() {
  return { title: (await getMessages()).notFound.title, robots: { index: false } };
}

/** Any address with nothing behind it, with a real 404 status for search engines. */
export default async function NotFound() {
  const m = await getMessages();
  return <main className="page-main">
    <div className="mx-auto mt-12 max-w-lg rounded-[10px] border border-rule bg-white p-10 text-center">
      <h1 className="text-2xl font-bold text-ink">{m.notFound.title}</h1>
      <p className="mt-2 text-sm text-ink-soft">{m.notFound.text}</p>
      <Link href="/products" className="btn-primary mt-6">{m.notFound.browse}</Link>
    </div>
  </main>;
}
