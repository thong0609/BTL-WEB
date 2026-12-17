"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { useMessages } from "@/i18n/client";
import type { AuthUser } from "@/lib/auth/session";
import type { Category } from "@/lib/catalog";
import { readCart } from "@/lib/order-intent";
import { SITE_NAME } from "@/lib/site";
import { LanguageSwitcher } from "./language-switcher";
import { CategoryIcon } from "./product-visual";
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

const iconProps = { viewBox: "0 0 24 24", "aria-hidden": true, fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const Check = () => <svg {...iconProps} className="h-3.5 w-3.5 shrink-0 text-enter"><path d="m5 12 4.5 4.5L19 7" /></svg>;

/** The thin strip above the brand bar: what the shop promises, with the policy and tracking links. */
function TopBar() {
  const m = useMessages();
  return (
    <div className="bg-night text-xs text-white/80">
      <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-1.5 sm:px-6">
        <ul aria-label={m.nav.promises} className="flex min-w-0 items-center gap-5">
          <li className="flex items-center gap-1.5"><Check />{m.nav.promiseDelivery}</li>
          <li className="hidden items-center gap-1.5 sm:flex"><Check />{m.nav.promiseCod}</li>
          <li className="hidden items-center gap-1.5 lg:flex"><Check />{m.nav.promiseReturns}</li>
        </ul>
        <div className="ml-auto flex shrink-0 items-center gap-4">
          <Link href="/track" className="hover:text-white">{m.nav.track}</Link>
          <Link href="/policies" className="hidden hover:text-white sm:inline">{m.footer.policies}</Link>
        </div>
      </div>
    </div>
  );
}

/** "Categories": a panel of every category under the brand bar, closed by Escape or a click elsewhere. */
function BrowseMenu({ categories }: { categories: Category[] }) {
  const m = useMessages();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative hidden md:block">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
        className="flex h-11 items-center gap-2 rounded-lg bg-cobalt-dark px-3.5 text-sm font-semibold text-white hover:bg-night"
      >
        <svg {...iconProps} className="h-5 w-5">{open ? <path d="M6 6l12 12M18 6 6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
        {m.nav.browse}
      </button>
      <div id={panelId} hidden={!open} className="absolute left-0 top-full z-50 mt-2 w-[min(40rem,calc(100vw-2rem))] rounded-xl bg-white p-3 text-ink shadow-xl ring-1 ring-black/5">
        <ul className="grid grid-cols-2 gap-1">
          {categories.map((category) => (
            <li key={category.id}>
              <Link href={`/products?category=${category.id}`} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-lg p-2 text-sm font-medium hover:bg-cobalt-wash hover:text-cobalt">
                <CategoryIcon category={category.slug} className="h-10 w-10 shrink-0" iconClassName="h-6 w-6" />
                {category.name}
              </Link>
            </li>
          ))}
        </ul>
        <Link href="/products" onClick={() => setOpen(false)} className="mt-2 block rounded-lg border-t border-rule px-2 pt-3 text-sm font-semibold text-cobalt hover:underline">
          {m.home.browseAll}
        </Link>
      </div>
    </div>
  );
}

function CategoryBar({ categories }: { categories: Category[] }) {
  const m = useMessages();
  const params = useSearchParams();
  const pathname = usePathname();
  const active = pathname === "/products" ? params.get("category") : null;
  const current = (selected: boolean) => (selected ? ("page" as const) : undefined);
  const link = "whitespace-nowrap border-b-2 border-transparent px-1 py-2.5 text-sm font-medium text-ink-soft hover:text-cobalt aria-[current=page]:border-cobalt aria-[current=page]:text-cobalt";
  return (
    <nav aria-label={m.nav.categories} className="flex items-center gap-5 overflow-x-auto">
      <Link href="/products" aria-current={current(pathname === "/products" && !active)} className={link}>{m.nav.allCategories}</Link>
      {categories.map((category) => (
        <Link key={category.id} href={`/products?category=${category.id}`} aria-current={current(active === category.id)} className={link}>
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
  const categories = useCategories();
  const inCart = useSyncExternalStore(subscribeCart, cartCount, () => 0);
  const isAdmin = user?.role === "ADMIN";
  const navLink = "whitespace-nowrap rounded-md px-2.5 py-2 text-sm font-medium text-white/90 hover:bg-white/10 hover:text-white";

  return (
    <header className="sticky top-0 z-40 shadow-sm">
      <TopBar />
      <div className="bg-cobalt">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-3 px-4 py-3 sm:px-6 md:gap-x-4">
          <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label={m.nav.homeAria(SITE_NAME)}>
            <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-[9px] bg-white font-display text-lg font-bold text-cobalt shadow-[inset_0_-3px_0_rgba(15,31,77,.18)]">C</span>
            <span className="hidden font-display text-xl font-bold tracking-tight text-white min-[400px]:block">{SITE_NAME}</span>
          </Link>
          <BrowseMenu categories={categories} />
          <Suspense fallback={<div className="order-last h-11 w-full md:order-none md:w-auto md:flex-1" />}>
            <SearchBox className="order-last w-full md:order-none md:w-auto md:flex-1" />
          </Suspense>
          <nav aria-label={m.nav.main} className="ml-auto flex items-center gap-0.5 md:ml-0">
            <LanguageSwitcher className="mr-1 border-white/30 bg-white" />
            {isAdmin
              ? <Link href="/admin" className={navLink}>{m.nav.admin}</Link>
              : <Link href="/orders" className={`hidden ${user ? "2xl:block" : "lg:block"} ${navLink}`}>{m.nav.myOrders}</Link>}
            {user ? (
              <>
                <Link href="/account" className={`max-w-28 truncate sm:max-w-40 ${navLink}`}>{user.fullName}</Link>
                <button type="button" disabled={busy} onClick={onLogout} className={navLink}>{m.nav.logout}</button>
              </>
            ) : (
              anonymous && <Link href="/login" className={navLink}>{m.nav.login}</Link>
            )}
            {!isAdmin && (
              <Link href="/checkout" aria-label={m.nav.cartAria(inCart)} className="ml-1 flex h-11 items-center gap-2 whitespace-nowrap rounded-lg bg-white px-3 text-sm font-semibold text-cobalt hover:bg-cobalt-wash sm:px-4">
                <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5"><path d="M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20 8H6.2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /><circle cx="9" cy="20" r="1.4" fill="currentColor" /><circle cx="17" cy="20" r="1.4" fill="currentColor" /></svg>
                <span className="hidden sm:inline">{m.nav.cart}</span>
                <span className="min-w-5 rounded-full bg-enter px-1.5 text-center text-xs font-bold tabular-nums text-ink">{inCart}</span>
              </Link>
            )}
          </nav>
        </div>
      </div>
      <div className="border-b border-rule bg-white">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <Suspense fallback={<div className="h-11" />}>
            <CategoryBar categories={categories} />
          </Suspense>
        </div>
      </div>
    </header>
  );
}
