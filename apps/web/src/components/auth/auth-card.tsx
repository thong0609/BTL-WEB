"use client";

import type { ReactNode } from "react";
import { useMessages } from "@/i18n/client";
import { SITE_NAME } from "@/lib/site";

const tick = <svg viewBox="0 0 24 24" aria-hidden="true" className="h-4 w-4 shrink-0 text-enter" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="m5 12 4.5 4.5L19 7" /></svg>;

/** Sign-in, sign-up and password pages: the form, beside a brand panel on wider screens. */
export function AuthCard({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  const t = useMessages().auth.aside;
  return (
    <main className="px-4 py-10 text-ink sm:py-14">
      <div className="mx-auto grid w-full max-w-3xl overflow-hidden rounded-2xl bg-white shadow-[0_10px_40px_rgba(15,31,77,.10)] ring-1 ring-black/5 md:grid-cols-[5fr_6fr]">
        <aside className="relative hidden flex-col overflow-hidden bg-gradient-to-br from-night via-cobalt-dark to-cobalt p-8 text-white md:flex">
          <p className="flex items-center gap-2.5 font-display text-lg font-bold">
            <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-white text-base text-cobalt">C</span>
            {SITE_NAME}
          </p>
          <div className="relative z-10 mt-10">
            <p className="font-display text-2xl font-bold leading-tight">{t.title}</p>
            <ul className="mt-5 space-y-3 text-sm text-white/85">
              <li className="flex items-start gap-2.5">{tick}{t.orders}</li>
              <li className="flex items-start gap-2.5">{tick}{t.addresses}</li>
              <li className="flex items-start gap-2.5">{tick}{t.reviews}</li>
            </ul>
          </div>
          <span aria-hidden="true" className="absolute -bottom-16 -right-16 h-56 w-56 rounded-full bg-white/10" />
        </aside>
        <div className="p-6 sm:p-8">
          <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
          {subtitle ? <p className="mt-1 text-sm text-ink-soft">{subtitle}</p> : null}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </main>
  );
}
