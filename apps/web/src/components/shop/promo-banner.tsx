"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { useMessages } from "@/i18n/client";

const SLIDES = [
  { key: "cod", href: "/products", tone: "bg-ink text-white", button: "bg-enter text-ink" },
  { key: "keyboards", href: "/products?q=ban%20phim", tone: "bg-cobalt text-white", button: "bg-white text-ink" },
  { key: "coupons", href: "/products?sort=NEWEST", tone: "bg-enter text-ink", button: "bg-ink text-white" },
] as const;
const EVERY_MS = 6000;
const LESS_MOTION = "(prefers-reduced-motion: reduce)";
function subscribe(onChange: () => void) {
  const query = window.matchMedia(LESS_MOTION);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/**
 * Promotions that take turns. They wait while pointed at, focused or paused, and never move
 * by themselves for someone who asked for less motion.
 */
export function PromoBanner() {
  const m = useMessages();
  const t = m.home.banners;
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [held, setHeld] = useState(false);
  // On the server, and until the browser says otherwise, nothing moves.
  const still = useSyncExternalStore(subscribe, () => window.matchMedia(LESS_MOTION).matches, () => true);
  useEffect(() => {
    if (paused || held || still) return;
    const timer = window.setInterval(() => setIndex((i) => (i + 1) % SLIDES.length), EVERY_MS);
    return () => window.clearInterval(timer);
  }, [paused, held, still]);

  const slide = SLIDES[index];
  const text = t.slides[slide.key];
  return <section aria-roledescription={t.carousel} aria-label={t.label} className="mx-auto max-w-6xl px-4 pt-8 sm:px-6"
    onPointerEnter={() => setHeld(true)} onPointerLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
    <div className={`relative overflow-hidden rounded-2xl px-6 py-8 sm:px-10 sm:py-10 ${slide.tone}`} aria-roledescription={t.slide} role="group" aria-label={t.position(index + 1, SLIDES.length)}>
      <p className="text-xs font-semibold uppercase tracking-[0.18em] opacity-80">{text.kicker}</p>
      <h2 className="mt-2 max-w-xl text-balance text-2xl font-bold sm:text-3xl">{text.title}</h2>
      <p className="mt-2 max-w-xl text-sm leading-6 opacity-90">{text.text}</p>
      <Link href={slide.href} className={`mt-5 inline-block rounded-lg px-5 py-2.5 text-sm font-semibold ${slide.button}`}>{text.cta}</Link>
    </div>
    <div className="mt-2 flex items-center justify-center gap-1">
      {SLIDES.map((s, i) => <button key={s.key} type="button" aria-label={t.goTo(i + 1)} aria-current={i === index ? "true" : undefined} onClick={() => setIndex(i)} className="group p-2">
        <span aria-hidden="true" className={`block h-2.5 rounded-full transition-all motion-reduce:transition-none ${i === index ? "w-6 bg-ink" : "w-2.5 bg-key-edge group-hover:bg-ink-soft"}`} />
      </button>)}
      {!still && <button type="button" onClick={() => setPaused(!paused)} className="ml-2 text-xs font-semibold text-ink-soft underline-offset-2 hover:underline">{paused ? t.play : t.pause}</button>}
    </div>
  </section>;
}
