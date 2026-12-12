"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { saveLocale, useLocale, useMessages } from "@/i18n/client";
import { LOCALES } from "@/i18n/config";

/** VI | EN. Keeps the page, cart and session: only the cookie changes, then a refresh. */
export function LanguageSwitcher({ className = "" }: { className?: string }) {
  const locale = useLocale();
  const m = useMessages();
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  return (
    <div role="group" aria-label={m.language.label} className={`flex items-center rounded-md border border-rule text-xs font-semibold ${className}`}>
      {LOCALES.map((option) => (
        <button
          key={option}
          type="button"
          lang={option}
          aria-label={m.language[option]}
          aria-pressed={option === locale}
          disabled={pending}
          onClick={() => {
            if (option === locale) return;
            saveLocale(option);
            startTransition(() => router.refresh());
          }}
          className={`px-2 py-1 uppercase first:rounded-l-md last:rounded-r-md ${option === locale ? "bg-ink text-white" : "text-ink-soft hover:bg-alu hover:text-ink"}`}
        >
          {option}
        </button>
      ))}
    </div>
  );
}
