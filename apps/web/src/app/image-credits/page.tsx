import type { Metadata } from "next";
import { getMessages } from "@/i18n/server";
import { IMAGE_CREDITS } from "@/lib/image-credits";
import { siteOrigin } from "@/lib/seo";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getMessages()).imageCredits.title, alternates: { canonical: new URL("/image-credits", siteOrigin()).toString() } };
}

const external = "text-cobalt underline-offset-2 hover:underline";

/** Credits the authors of the product photos, as CC BY and CC BY-SA require. */
export default async function ImageCreditsPage() {
  const m = await getMessages();
  const t = m.imageCredits;
  return <main className="page-main">
    <h1 className="page-title">{t.title}</h1>
    <p className="mt-4 max-w-3xl leading-7 text-ink-soft">{t.intro}</p>
    <div className="mt-8 overflow-x-auto">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <thead className="border-b border-rule text-ink-soft">
          <tr><th scope="col" className="py-2 pr-4 font-semibold">{t.product}</th><th scope="col" className="py-2 pr-4 font-semibold">{t.author}</th><th scope="col" className="py-2 pr-4 font-semibold">{t.license}</th><th scope="col" className="py-2 font-semibold">{t.source}</th></tr>
        </thead>
        <tbody>
          {IMAGE_CREDITS.map((credit) => <tr key={credit.sku} className="border-b border-rule align-top">
            <td className="py-3 pr-4">{credit.product}</td>
            <td className="py-3 pr-4">{credit.author}</td>
            <td className="whitespace-nowrap py-3 pr-4"><a href={credit.licenseUrl} className={external} rel="license noopener" target="_blank">{credit.license}</a></td>
            <td className="py-3"><a href={credit.source} className={external} rel="noopener" target="_blank">{credit.title}</a></td>
          </tr>)}
        </tbody>
      </table>
    </div>
  </main>;
}
