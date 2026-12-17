"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { useMessages } from "@/i18n/client";
import { CategoryIcon } from "./product-visual";

const SLIDES = [
  { key: "cod", href: "/products", art: "box", tone: "bg-gradient-to-br from-night via-cobalt-dark to-cobalt text-white", button: "bg-enter text-ink hover:bg-white" },
  { key: "keyboards", href: "/products?q=ban%20phim", art: "ban-phim", tone: "bg-gradient-to-br from-cobalt to-sky-500 text-white", button: "bg-white text-cobalt hover:bg-enter hover:text-ink" },
  { key: "coupons", href: "/products?sort=NEWEST", art: "tai-nghe", tone: "bg-gradient-to-br from-enter to-orange-400 text-ink", button: "bg-ink text-white hover:bg-night" },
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
export function PromoBanner({ className = "" }: { className?: string }) {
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
  return <section aria-roledescription={t.carousel} aria-label={t.label} className={`relative min-h-64 overflow-hidden rounded-xl ${slide.tone} ${className}`}
    onPointerEnter={() => setHeld(true)} onPointerLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
    <div className="relative z-10 flex h-full flex-col justify-center px-6 pb-14 pt-8 sm:px-10" aria-roledescription={t.slide} role="group" aria-label={t.position(index + 1, SLIDES.length)}>
      <p className="text-xs font-semibold uppercase tracking-[0.18em] opacity-80">{text.kicker}</p>
      <h2 className="mt-2 max-w-md text-balance text-2xl font-bold sm:text-[2rem] sm:leading-tight">{text.title}</h2>
      <p className="mt-3 max-w-sm text-sm leading-6 opacity-90">{text.text}</p>
      <Link href={slide.href} className={`mt-5 inline-block self-start rounded-lg px-5 py-2.5 text-sm font-semibold transition-colors ${slide.button}`}>{text.cta}</Link>
    </div>
    <div aria-hidden="true" className="pointer-events-none absolute -right-6 top-1/2 hidden -translate-y-1/2 rotate-[-8deg] sm:block">
      <CategoryIcon category={slide.art} className="h-56 w-56 rounded-[2.5rem]" tone="bg-white/15 text-current" iconClassName="h-36 w-36" />
    </div>
    <div className="absolute inset-x-0 bottom-3 z-10 flex items-center justify-center gap-1">
      {SLIDES.map((s, i) => <button key={s.key} type="button" aria-label={t.goTo(i + 1)} aria-current={i === index ? "true" : undefined} onClick={() => setIndex(i)} className="group p-1.5">
        <span aria-hidden="true" className={`block h-2 rounded-full bg-current transition-all motion-reduce:transition-none ${i === index ? "w-6" : "w-2 opacity-40 group-hover:opacity-70"}`} />
      </button>)}
      {!still && <button type="button" onClick={() => setPaused(!paused)} className="ml-2 text-xs font-semibold opacity-80 underline-offset-2 hover:underline hover:opacity-100">{paused ? t.play : t.pause}</button>}
    </div>
  </section>;
}
