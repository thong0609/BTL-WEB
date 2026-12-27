import Link from "next/link";
import { getLocale, getMessages } from "@/i18n/server";
import { POLICIES, POLICY_SLUGS } from "@/i18n/messages/policies";
import { SITE_NAME } from "@/lib/site";

const link = "text-white/70 hover:text-white";
const heading = "font-sans text-sm font-semibold uppercase tracking-wider text-white";

export async function SiteFooter() {
  const m = await getMessages();
  const policies = POLICIES[await getLocale()];
  return (
    <footer className="mt-12 bg-night text-sm">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <div>
          <p className="flex items-center gap-2.5 font-display text-lg font-bold text-white">
            <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-white text-base text-cobalt">C</span>
            {SITE_NAME}
          </p>
          <p className="mt-3 max-w-xs leading-6 text-white/70">{m.footer.about(m.meta.tagline)}</p>
          <ul className="mt-5 flex flex-wrap gap-2 text-xs font-semibold">
            <li className="rounded-md bg-white/10 px-2.5 py-1 text-white/90">{m.footer.cod}</li>
            <li className="rounded-md bg-white/10 px-2.5 py-1 text-white/90">{m.footer.transfer}</li>
          </ul>
        </div>
        <div>
          <h2 className={heading}>{m.footer.shop}</h2>
          <ul className="mt-4 space-y-2.5">
            <li><Link href="/products" className={link}>{m.footer.allProducts}</Link></li>
            <li><Link href="/checkout" className={link}>{m.footer.cart}</Link></li>
          </ul>
        </div>
        <div>
          <h2 className={heading}>{m.footer.account}</h2>
          <ul className="mt-4 space-y-2.5">
            <li><Link href="/orders" className={link}>{m.footer.myOrders}</Link></li>
            <li><Link href="/track" className={link}>{m.footer.trackOrder}</Link></li>
            <li><Link href="/account" className={link}>{m.footer.accountInfo}</Link></li>
          </ul>
        </div>
        <div>
          <h2 className={heading}>{m.footer.policies}</h2>
          <ul className="mt-4 space-y-2.5">
            {POLICY_SLUGS.map((slug) => <li key={slug}><Link href={`/policies/${slug}`} className={link}>{policies[slug].title}</Link></li>)}
            <li><Link href="/image-credits" className={link}>{m.footer.imageCredits}</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-white/10">
        <p className="mx-auto max-w-6xl px-4 py-5 text-xs text-white/50 sm:px-6">{m.footer.copyright(new Date().getFullYear(), SITE_NAME)}</p>
      </div>
    </footer>
  );
}
