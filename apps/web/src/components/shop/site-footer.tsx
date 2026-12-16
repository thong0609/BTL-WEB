import Link from "next/link";
import { getLocale, getMessages } from "@/i18n/server";
import { POLICIES, POLICY_SLUGS } from "@/i18n/messages/policies";
import { SITE_NAME } from "@/lib/site";

const link = "text-ink-soft hover:text-cobalt";

export async function SiteFooter() {
  const m = await getMessages();
  const policies = POLICIES[await getLocale()];
  return (
    <footer className="mt-20 border-t border-rule bg-white text-sm">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <div>
          <p className="font-display text-lg font-bold text-ink">{SITE_NAME}</p>
          <p className="mt-2 max-w-xs leading-6 text-ink-soft">{m.footer.about(m.meta.tagline)}</p>
        </div>
        <div>
          <h2 className="font-sans text-sm font-semibold tracking-normal text-ink">{m.footer.shop}</h2>
          <ul className="mt-3 space-y-2">
            <li><Link href="/products" className={link}>{m.footer.allProducts}</Link></li>
            <li><Link href="/checkout" className={link}>{m.footer.cart}</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="font-sans text-sm font-semibold tracking-normal text-ink">{m.footer.account}</h2>
          <ul className="mt-3 space-y-2">
            <li><Link href="/orders" className={link}>{m.footer.myOrders}</Link></li>
            <li><Link href="/track" className={link}>{m.footer.trackOrder}</Link></li>
            <li><Link href="/account" className={link}>{m.footer.accountInfo}</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="font-sans text-sm font-semibold tracking-normal text-ink">{m.footer.policies}</h2>
          <ul className="mt-3 space-y-2">
            {POLICY_SLUGS.map((slug) => <li key={slug}><Link href={`/policies/${slug}`} className={link}>{policies[slug].title}</Link></li>)}
          </ul>
        </div>
      </div>
      <div className="border-t border-rule">
        <p className="mx-auto max-w-6xl px-4 py-5 text-xs text-muted sm:px-6">{m.footer.copyright(new Date().getFullYear(), SITE_NAME)}</p>
      </div>
    </footer>
  );
}
