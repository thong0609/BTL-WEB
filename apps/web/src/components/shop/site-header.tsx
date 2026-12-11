"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import type { AuthUser } from "@/lib/auth/session";
import { readCart } from "@/lib/order-intent";
import { ADMIN_LINKS, SITE_NAME } from "@/lib/site";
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

function SearchBox({ className = "" }: { className?: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const pathname = usePathname();
  const input = useRef<HTMLInputElement>(null);
  const current = pathname === "/products" ? params.get("q") ?? "" : "";
  const [draft, setDraft] = useState<{ base: string; text: string }>({ base: current, text: current });
  // A new URL (another search, the back button) replaces what was typed.
  const text = draft.base === current ? draft.text : current;

  // "/" jumps to the search box from anywhere on the page, unless the person is already typing.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable=true]")) return;
      event.preventDefault();
      input.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    const q = text.trim();
    router.push(q ? `/products?q=${encodeURIComponent(q)}` : "/products");
  }

  return (
    <form role="search" onSubmit={submit} className={`group relative ${className}`}>
      <label htmlFor="site-search" className="sr-only">Tìm sản phẩm</label>
      <input
        ref={input}
        id="site-search"
        type="search"
        value={text}
        onChange={(event) => setDraft({ base: current, text: event.target.value })}
        placeholder="Tìm chuột, bàn phím, tai nghe…"
        aria-keyshortcuts="/"
        className="peer h-11 w-full rounded-lg border border-rule bg-alu pl-10 pr-14 text-base md:pr-24 text-ink placeholder:text-muted focus:border-cobalt focus:bg-white focus:outline-2 focus:outline-cobalt sm:text-sm"
      />
      <svg viewBox="0 0 20 20" aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted">
        <circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" strokeWidth="1.8" />
        <path d="m14 14 4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      <span aria-hidden="true" className="kbd pointer-events-none absolute right-[4.25rem] top-1/2 hidden -translate-y-1/2 peer-focus:invisible md:inline-flex">/</span>
      <button type="submit" className="absolute right-1.5 top-1/2 h-8 -translate-y-1/2 rounded-md px-3 text-sm font-semibold text-cobalt hover:bg-cobalt-wash">
        Tìm
      </button>
    </form>
  );
}

function CategoryBar() {
  const categories = useCategories();
  const params = useSearchParams();
  const pathname = usePathname();
  const active = pathname === "/products" ? params.get("category") : null;
  const current = (selected: boolean) => (selected ? ("page" as const) : undefined);
  return (
    <nav aria-label="Danh mục sản phẩm" className="-mx-1 flex items-center gap-2 overflow-x-auto px-1 pb-3 pt-1">
      <Link href="/products" aria-current={current(pathname === "/products" && !active)} className="keycap">Tất cả</Link>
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
  const pathname = usePathname();
  const inCart = useSyncExternalStore(subscribeCart, cartCount, () => 0);
  const isAdmin = user?.role === "ADMIN";
  const navLink = "whitespace-nowrap rounded-md px-3 py-2 text-sm text-ink-soft hover:bg-alu hover:text-ink";

  return (
    <header className="sticky top-0 z-40 border-b border-rule bg-white">
      {isAdmin && (
        <div className="bg-ink text-white/80">
          <nav aria-label="Quản trị" className="mx-auto flex max-w-6xl items-center gap-1 overflow-x-auto px-4 py-1.5 text-sm sm:px-6">
            <span className="mr-2 text-white/60">Quản trị</span>
            {ADMIN_LINKS.map((link) => {
              const selected = link.href === "/admin" ? pathname === "/admin" : pathname.startsWith(link.href);
              return (
                <Link key={link.href} href={link.href} aria-current={selected ? "page" : undefined} className={`whitespace-nowrap rounded px-2.5 py-1 ${selected ? "bg-white/15 text-white" : "hover:bg-white/10 hover:text-white"}`}>
                  {link.label}
                </Link>
              );
            })}
          </nav>
        </div>
      )}
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-3 py-3 sm:gap-x-6">
          <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label={`${SITE_NAME} – Trang chủ`}>
            <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-[8px] border border-b-[3px] border-ink bg-ink font-display text-lg font-bold text-enter">C</span>
            <span className="hidden font-display text-xl font-bold tracking-tight text-ink min-[400px]:block">{SITE_NAME}</span>
          </Link>
          <Suspense fallback={<div className="order-last h-11 w-full md:order-none md:w-auto md:flex-1" />}>
            <SearchBox className="order-last w-full md:order-none md:w-auto md:flex-1" />
          </Suspense>
          <nav aria-label="Điều hướng chính" className="ml-auto flex items-center gap-1 md:ml-0">
            {!isAdmin && <Link href="/orders" className={`hidden sm:block ${navLink}`}>Đơn của tôi</Link>}
            {user ? (
              <>
                <Link href="/account" className={`max-w-28 truncate font-medium text-ink sm:max-w-40 ${navLink}`}>{user.fullName}</Link>
                <button type="button" disabled={busy} onClick={onLogout} className={navLink}>Đăng xuất</button>
              </>
            ) : (
              anonymous && <Link href="/login" className={`font-medium text-ink ${navLink}`}>Đăng nhập</Link>
            )}
            {!isAdmin && (
              <Link href="/checkout" aria-label={`Giỏ hàng, ${inCart} sản phẩm`} className="ml-1 flex items-center gap-2 whitespace-nowrap rounded-lg bg-ink px-3 py-2 text-sm font-semibold text-white hover:bg-ink/90 sm:px-4">
                <svg viewBox="0 0 24 24" aria-hidden="true" className="h-4 w-4"><path d="M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20 8H6.2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /><circle cx="9" cy="20" r="1.4" fill="currentColor" /><circle cx="17" cy="20" r="1.4" fill="currentColor" /></svg>
                <span className="hidden sm:inline">Giỏ hàng</span>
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
