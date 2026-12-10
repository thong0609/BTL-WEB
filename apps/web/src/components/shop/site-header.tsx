"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, useSyncExternalStore, type FormEvent } from "react";
import type { AuthUser } from "@/lib/auth/session";
import { readCart } from "@/lib/order-intent";
import { ADMIN_LINKS, SITE_NAME, SITE_TAGLINE } from "@/lib/site";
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
  const current = pathname === "/products" ? params.get("q") ?? "" : "";
  const [draft, setDraft] = useState<{ base: string; text: string }>({ base: current, text: current });
  // A new URL (another search, the back button) replaces what was typed.
  const text = draft.base === current ? draft.text : current;

  function submit(event: FormEvent) {
    event.preventDefault();
    const q = text.trim();
    router.push(q ? `/products?q=${encodeURIComponent(q)}` : "/products");
  }

  return (
    <form role="search" onSubmit={submit} className={`relative ${className}`}>
      <label htmlFor="site-search" className="sr-only">Tìm sản phẩm</label>
      <input
        id="site-search"
        type="search"
        value={text}
        onChange={(event) => setDraft({ base: current, text: event.target.value })}
        placeholder="Bạn cần tìm chuột, bàn phím, tai nghe…?"
        className="h-11 w-full rounded-full border border-slate-200 bg-slate-50 pl-11 pr-24 text-base sm:text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-600/20"
      />
      <svg viewBox="0 0 20 20" aria-hidden="true" className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400">
        <circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" strokeWidth="1.8" />
        <path d="m14 14 4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      <button type="submit" className="absolute right-1.5 top-1/2 h-8 -translate-y-1/2 rounded-full bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800">
        Tìm kiếm
      </button>
    </form>
  );
}

function CategoryBar() {
  const categories = useCategories();
  const params = useSearchParams();
  const pathname = usePathname();
  const active = pathname === "/products" ? params.get("category") : null;
  const item = (selected: boolean) =>
    `whitespace-nowrap rounded-full px-3 py-1.5 transition ${selected ? "bg-teal-50 font-semibold text-teal-800" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"}`;
  return (
    <nav aria-label="Danh mục sản phẩm" className="-mx-1 flex items-center gap-1 overflow-x-auto px-1 py-2 text-sm">
      <Link href="/products" className={item(pathname === "/products" && !active)}>Tất cả sản phẩm</Link>
      {categories.map((category) => (
        <Link key={category.id} href={`/products?category=${category.id}`} className={item(active === category.id)}>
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

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      {isAdmin && (
        <div className="bg-slate-900 text-slate-200">
          <nav aria-label="Quản trị" className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-4 py-1.5 text-xs sm:px-6">
            <span className="mr-2 font-semibold uppercase tracking-wider text-slate-400">Quản trị</span>
            {ADMIN_LINKS.map((link) => {
              const selected = link.href === "/admin" ? pathname === "/admin" : pathname.startsWith(link.href);
              return (
                <Link key={link.href} href={link.href} className={`whitespace-nowrap rounded px-2.5 py-1 ${selected ? "bg-white/15 text-white" : "hover:bg-white/10 hover:text-white"}`}>
                  {link.label}
                </Link>
              );
            })}
          </nav>
        </div>
      )}
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3 py-3 sm:gap-x-8">
          <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label={`${SITE_NAME} – Trang chủ`}>
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-lg font-black text-white">C</span>
            <span className="leading-tight">
              <span className="hidden text-lg font-bold tracking-tight text-slate-900 min-[400px]:block">{SITE_NAME}</span>
              <span className="hidden text-[11px] text-slate-500 sm:block">{SITE_TAGLINE}</span>
            </span>
          </Link>
          <Suspense fallback={<div className="order-last h-11 w-full md:order-none md:w-auto md:flex-1" />}>
            <SearchBox className="order-last w-full md:order-none md:w-auto md:flex-1" />
          </Suspense>
          <nav aria-label="Điều hướng chính" className="ml-auto flex items-center gap-1 text-sm md:ml-0">
            {!isAdmin && (
              <Link href="/orders" className="hidden rounded-lg px-3 py-2 text-slate-700 hover:bg-slate-100 sm:block">Đơn của tôi</Link>
            )}
            {user ? (
              <>
                <Link href="/account" className="max-w-28 truncate rounded-lg px-3 py-2 font-medium sm:max-w-40 text-slate-900 hover:bg-slate-100">{user.fullName}</Link>
                <button type="button" disabled={busy} onClick={onLogout} className="whitespace-nowrap rounded-lg px-3 py-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900">Đăng xuất</button>
              </>
            ) : (
              anonymous && <Link href="/login" className="whitespace-nowrap rounded-lg px-3 py-2 font-medium text-slate-900 hover:bg-slate-100">Đăng nhập</Link>
            )}
            {!isAdmin && (
              <Link href="/checkout" aria-label={`Giỏ hàng, ${inCart} sản phẩm`} className="relative ml-1 flex items-center gap-2 whitespace-nowrap rounded-full bg-teal-700 px-3 py-2 font-semibold text-white hover:bg-teal-800 sm:px-4">
                <svg viewBox="0 0 24 24" aria-hidden="true" className="h-4 w-4"><path d="M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20 8H6.2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /><circle cx="9" cy="20" r="1.4" fill="currentColor" /><circle cx="17" cy="20" r="1.4" fill="currentColor" /></svg>
                <span className="hidden sm:inline">Giỏ hàng</span>
                <span className="min-w-5 rounded-full bg-white px-1.5 text-center text-xs font-bold text-teal-800">{inCart}</span>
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
