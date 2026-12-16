"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useMessages } from "@/i18n/client";
import { useSiteSession } from "@/components/order-session";
import { AdminCountsProvider, useAdminCounts } from "@/components/admin/admin-counts";
import { LanguageSwitcher } from "@/components/shop/language-switcher";
import { ADMIN_LINKS, SITE_NAME, isCurrentAdminLink, type AdminLink } from "@/lib/site";

/** Small line icons, drawn on a 24px grid like the cart icon of the store header. */
const ICONS: Record<AdminLink["key"], ReactNode> = {
  overview: <><rect x="3.5" y="3.5" width="7" height="7" rx="1.5" /><rect x="13.5" y="3.5" width="7" height="4.5" rx="1.5" /><rect x="13.5" y="11" width="7" height="9.5" rx="1.5" /><rect x="3.5" y="13.5" width="7" height="7" rx="1.5" /></>,
  orders: <><path d="M6 3.5h12a1 1 0 0 1 1 1v16l-3-2-3 2-3-2-3 2-2-1.4V4.5a1 1 0 0 1 1-1Z" /><path d="M8.5 8.5h7M8.5 12h7" /></>,
  products: <><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" /><path d="m4 7.5 8 4.5 8-4.5M12 12v9" /></>,
  categories: <><path d="M3.5 7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7Z" /></>,
  coupons: <><path d="M3.5 7.5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2V10a2 2 0 0 0 0 4v2.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V14a2 2 0 0 0 0-4V7.5Z" /><path d="m9.5 14.5 5-5" /><circle cx="9.75" cy="9.75" r=".9" /><circle cx="14.25" cy="14.25" r=".9" /></>,
  reports: <><path d="M4 20.5h16" /><rect x="5.5" y="12" width="3" height="6" rx=".75" /><rect x="10.5" y="7" width="3" height="11" rx=".75" /><rect x="15.5" y="9.5" width="3" height="8.5" rx=".75" /></>,
  reviews: <><path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3.5Z" /></>,
  questions: <><path d="M4.5 5.5h15v10h-8l-4 3.5v-3.5h-3z" /><path d="M10 9a2 2 0 1 1 2.6 1.9c-.4.2-.6.5-.6.9v.2" /><path d="M12 13.6v.01" /></>,
  inventory: <><rect x="3.5" y="13" width="7.5" height="7.5" rx="1" /><rect x="13" y="13" width="7.5" height="7.5" rx="1" /><rect x="8.25" y="3.5" width="7.5" height="7.5" rx="1" /></>,
  system: <><circle cx="12" cy="12" r="3" /><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1" /></>,
};

function Icon({ name }: { name: AdminLink["key"] }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{ICONS[name]}</svg>;
}

/** A count beside a section, for the work waiting there; screen readers hear it as words. */
function Badge({ name }: { name: AdminLink["key"] }) {
  const m = useMessages();
  const counts = useAdminCounts();
  let count = 0;
  let words = "";
  if (name === "orders" && counts?.orders?.ok) {
    count = counts.orders.value.byStatus.AWAITING_CONFIRMATION;
    words = m.admin.overview.badge.orders(count);
  } else if (name === "inventory" && counts?.lowStock?.ok) {
    count = counts.lowStock.value;
    words = m.admin.overview.badge.inventory(count);
  }
  if (count <= 0) return null;
  return <>
    <span aria-hidden="true" className="ml-auto min-w-6 rounded-full bg-enter px-1.5 text-center text-xs font-bold leading-5 text-ink">{count > 99 ? "99+" : count}</span>
    <span className="sr-only">, {words}</span>
  </>;
}

/**
 * The admin area's own frame: a sidebar of sections and a slim top bar, without the store's
 * search, cart and categories. Each page still checks the session itself (SessionGate admin),
 * so someone who is not an admin only ever sees that page's own message, never the sidebar.
 */
export function AdminShell({ children }: { children: ReactNode }) {
  const m = useMessages();
  const pathname = usePathname();
  const { user, busy, logout } = useSiteSession();
  // The page the phone menu was opened on: choosing a section moves on and so closes it.
  const [openOn, setOpenOn] = useState<string | null>(null);
  const open = openOn === pathname;
  const setOpen = (value: boolean) => setOpenOn(value ? pathname : null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpenOn(null);
      toggle.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const brand = (
    <Link href="/admin" className="flex items-center gap-2.5" aria-label={`${SITE_NAME} – ${m.admin.shell.name}`}>
      <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-[8px] border border-b-[3px] border-black/40 bg-ink font-display text-lg font-bold text-enter">C</span>
      <span className="leading-tight">
        <span className="block font-display text-lg font-bold text-white">{SITE_NAME}</span>
        <span className="block text-xs font-medium uppercase tracking-[0.12em] text-enter">{m.admin.shell.name}</span>
      </span>
    </Link>
  );

  if (user?.role !== "ADMIN") {
    return (
      <div className="min-h-screen">
        <div className="flex items-center gap-3 bg-mat px-4 py-3 sm:px-6">{brand}<LanguageSwitcher className="ml-auto border-white/20 bg-white" /></div>
        {children}
      </div>
    );
  }

  const current = ADMIN_LINKS.find((link) => isCurrentAdminLink(link.href, pathname));

  return (
    <AdminCountsProvider>
    <div className="min-h-screen lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <aside
        id="admin-sidebar"
        className={`fixed inset-y-0 left-0 z-50 flex w-60 flex-col bg-mat text-white/75 motion-safe:transition-transform lg:sticky lg:top-0 lg:z-auto lg:h-screen lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full max-lg:invisible"}`}
      >
        <div className="flex h-16 items-center border-b border-white/10 px-5">{brand}</div>
        <nav aria-label={m.admin.shell.sections} className="flex-1 overflow-y-auto px-3 py-4">
          <ul className="space-y-1">
            {ADMIN_LINKS.map((link) => {
              const selected = link === current;
              return (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    aria-current={selected ? "page" : undefined}
                    className={`relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${selected ? "bg-white/10 text-white before:absolute before:inset-y-2 before:left-0 before:w-1 before:rounded-full before:bg-enter" : "hover:bg-white/5 hover:text-white"}`}
                  >
                    <Icon name={link.key} />
                    {m.nav.adminLinks[link.key]}
                    <Badge name={link.key} />
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="border-t border-white/10 p-3">
          <Link href="/" className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm hover:bg-white/5 hover:text-white">
            <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M10 6 4 12l6 6M4 12h16" /></svg>
            {m.admin.shell.backToStore}
          </Link>
        </div>
      </aside>
      {open && <div aria-hidden="true" className="fixed inset-0 z-40 bg-ink/50 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-rule bg-white px-4 sm:px-6">
          <button
            ref={toggle}
            type="button"
            className="-ml-1 rounded-md p-2 text-ink-soft hover:bg-alu hover:text-ink lg:hidden"
            aria-controls="admin-sidebar"
            aria-expanded={open}
            aria-label={open ? m.admin.shell.closeMenu : m.admin.shell.openMenu}
            onClick={() => setOpen(!open)}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
          </button>
          <p className="truncate font-display text-lg font-semibold text-ink">{current ? m.nav.adminLinks[current.key] : m.admin.shell.name}</p>
          <div className="ml-auto flex items-center gap-1">
            <LanguageSwitcher className="mr-1" />
            <Link href="/account" title={m.admin.shell.signedInAs(user.fullName)} className="hidden max-w-40 truncate rounded-md px-3 py-2 text-sm font-medium text-ink hover:bg-alu sm:block">{user.fullName}</Link>
            <button type="button" disabled={busy} onClick={logout} className="whitespace-nowrap rounded-md px-3 py-2 text-sm text-ink-soft hover:bg-alu hover:text-ink">{m.nav.logout}</button>
          </div>
        </header>
        <div className="flex-1">{children}</div>
      </div>
    </div>
    </AdminCountsProvider>
  );
}
