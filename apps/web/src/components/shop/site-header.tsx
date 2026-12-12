"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useSyncExternalStore } from "react";
import { useMessages } from "@/i18n/client";
import type { AuthUser } from "@/lib/auth/session";
import { readCart } from "@/lib/order-intent";
import { ADMIN_LINKS, SITE_NAME } from "@/lib/site";
import { LanguageSwitcher } from "./language-switcher";
import { SearchBox } from "./search-box";
import { useCategories } from "./use-categories";

function subscribeCart(listener: () => void) {
  window.addEventListener("commerce:cart-changed", listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener("commerce:cart-changed", listener);
    window.removeEventListener("storage", listener);
  };
}
function cartCount() {
  try {
    return readCart(sessionStorage).reduce((sum, item) => sum + item.quantity, 0);
  } catch {
    return 0;
  }
}

function CategoryBar() {
  const m = useMessages();
  const categories = useCategories();
  const params = useSearchParams();
  const pathname = usePathname();
  const active = pathname === "/products" ? params.get("category") : null;
  const current = (selected: boolean) => (selected ? ("page" as const) : undefined);
  return (
    <nav aria-label={m.nav.categories} className="-mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-3 pt-1">
      <Link href="/products" aria-current={current(pathname === "/products" && !active)} className="keycap">{m.nav.allCategories}</Link>
      {categories.map((category) => (
        <Link key={category.id} href={`/products?category=${category.id}`} aria-current={current(active === category.id)} className="keycap">
          {category.name}
        </Link>
      ))}
    </nav>
  );
}

export function SiteHeader({
  user,
  anonymous,
  busy,
  onLogout,
}: {
  user: AuthUser | null;
  anonymous: boolean;
  busy: boolean;
  onLogout: () => void;
}) {
  const m = useMessages();
  const pathname = usePathname();
  const inCart = useSyncExternalStore(subscribeCart, cartCount, () => 0);
  const isAdmin = user?.role === "ADMIN";
  const navLink = "whitespace-nowrap rounded-md px-3 py-2 text-sm text-ink-soft hover:bg-alu hover:text-ink";

  return (
    <header className="sticky top-0 z-40 border-b border-rule bg-white">
      {isAdmin && (
        <div className="bg-ink text-white/80">
          <nav aria-label={m.nav.admin} className="mx-auto flex max-w-6xl items-center gap-1 overflow-x-auto px-4 py-1.5 text-sm sm:px-6">
            <span className="mr-2 text-white/60">{m.nav.admin}</span>
            {ADMIN_LINKS.map((link) => {
              const selected = link.href === "/admin" ? pathname === "/admin" : pathname.startsWith(link.href);
              return (
                <Link key={link.href} href={link.href} aria-current={selected ? "page" : undefined} className={`whitespace-nowrap rounded px-2.5 py-1 ${selected ? "bg-white/15 text-white" : "hover:bg-white/10 hover:text-white"}`}>
                  {m.nav.adminLinks[link.key]}
                </Link>
              );
            })}
          </nav>
        </div>
      )}
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-3 py-3 sm:gap-x-6">
          <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label={m.nav.homeAria(SITE_NAME)}>
            <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-[8px] border border-b-[3px] border-ink bg-ink font-display text-lg font-bold text-enter">C</span>
            <span className="hidden font-display text-xl font-bold tracking-tight text-ink min-[400px]:block">{SITE_NAME}</span>
          </Link>
          <Suspense fallback={<div className="order-last h-11 w-full md:order-none md:w-auto md:flex-1" />}>
            <SearchBox className="order-last w-full md:order-none md:w-auto md:flex-1" />
          </Suspense>
          <nav aria-label={m.nav.main} className="ml-auto flex items-center gap-1 md:ml-0">
            <LanguageSwitcher className="mr-1" />
            {!isAdmin && <Link href="/orders" className={`hidden sm:block ${navLink}`}>{m.nav.myOrders}</Link>}
            {user ? (
              <>
                <Link href="/account" className={`max-w-28 truncate font-medium text-ink sm:max-w-40 ${navLink}`}>{user.fullName}</Link>
                <button type="button" disabled={busy} onClick={onLogout} className={navLink}>{m.nav.logout}</button>
              </>
            ) : (
              anonymous && <Link href="/login" className={`font-medium text-ink ${navLink}`}>{m.nav.login}</Link>
            )}
            {!isAdmin && (
              <Link href="/checkout" aria-label={m.nav.cartAria(inCart)} className="ml-1 flex items-center gap-2 whitespace-nowrap rounded-lg bg-ink px-3 py-2 text-sm font-semibold text-white hover:bg-ink/90 sm:px-4">
                <svg viewBox="0 0 24 24" aria-hidden="true" className="h-4 w-4"><path d="M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20 8H6.2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /><circle cx="9" cy="20" r="1.4" fill="currentColor" /><circle cx="17" cy="20" r="1.4" fill="currentColor" /></svg>
                <span className="hidden sm:inline">{m.nav.cart}</span>
                <span className="min-w-5 rounded bg-enter px-1.5 text-center text-xs font-bold tabular-nums text-ink">{inCart}</span>
              </Link>
            )}
          </nav>
        </div>
        <Suspense fallback={null}>
          <CategoryBar />
        </Suspense>
      </div>
    </header>
  );
}
