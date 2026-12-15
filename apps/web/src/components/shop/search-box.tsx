"use client";

import { productPath } from "@/lib/seo";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useMessages } from "@/i18n/client";
import { fetchSuggestions, type ProductSuggestion } from "@/lib/catalog";
import { highlightMatches } from "@/lib/search-text";
import { PriceTag } from "./price-tag";
import { ProductVisual } from "./product-visual";

const MIN_CHARS = 2;
const DEBOUNCE_MS = 200;

type Result = { query: string; items: ProductSuggestion[] };

function Highlighted({ text, query }: { text: string; query: string }) {
  return (
    <>
      {highlightMatches(text, query).map((part, index) =>
        part.match ? <mark key={index} className="bg-transparent font-semibold text-ink">{part.text}</mark> : <span key={index}>{part.text}</span>,
      )}
    </>
  );
}

/** Site search: suggestions while typing (accent-insensitive), Enter for the full list. */
export function SearchBox({ className = "" }: { className?: string }) {
  const m = useMessages();
  const router = useRouter();
  const params = useSearchParams();
  const pathname = usePathname();
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const current = pathname === "/products" ? params.get("q") ?? "" : "";
  const [draft, setDraft] = useState<{ base: string; text: string }>({ base: current, text: current });
  // A new URL (another search, the back button) replaces what was typed.
  const text = draft.base === current ? draft.text : current;
  const query = text.trim();

  const [open, setOpen] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [active, setActive] = useState<{ query: string; index: number }>({ query: "", index: -1 });

  // "/" jumps to the search box from anywhere on the page, unless the person is already typing.
  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable=true]")) return;
      event.preventDefault();
      input.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Ask Catalog once typing pauses; a newer keystroke cancels the older request.
  useEffect(() => {
    if (!open || query.length < MIN_CHARS) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      fetchSuggestions(query, controller.signal)
        .then((items) => setResult({ query, items }))
        .catch(() => {
          // Suggestions are optional: on failure the box behaves like a plain search form.
          if (!controller.signal.aborted) setResult({ query, items: [] });
        });
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [open, query]);

  // Earlier results stay on screen while the next ones load, so the list does not flicker.
  const shown = open && query.length >= MIN_CHARS && result ? result : null;
  const items = shown?.items ?? [];
  const optionCount = shown ? items.length + 1 : 0; // + "see all results"
  const activeIndex = shown && active.query === shown.query ? active.index : -1;
  const optionId = (index: number) => `${listId}-option-${index}`;

  function close() {
    setOpen(false);
    setActive({ query: "", index: -1 });
  }

  function searchAll() {
    close();
    router.push(query ? `/products?q=${encodeURIComponent(query)}` : "/products");
  }

  function openProduct(item: ProductSuggestion) {
    close();
    input.current?.blur();
    router.push(productPath(item));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    searchAll();
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!shown) {
        setOpen(true);
        return;
      }
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next = activeIndex === -1 && step < 0 ? optionCount - 1 : (activeIndex + step + optionCount) % optionCount;
      setActive({ query: shown.query, index: next });
    } else if (event.key === "Enter" && activeIndex >= 0) {
      event.preventDefault();
      if (activeIndex < items.length) openProduct(items[activeIndex]);
      else searchAll();
    } else if (event.key === "Escape" && shown) {
      // Without this, the browser would also clear a type="search" field.
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      close();
    }
  }

  return (
    <form role="search" onSubmit={submit} className={`group relative ${className}`}>
      <label htmlFor="site-search" className="sr-only">{m.search.label}</label>
      <input
        ref={input}
        id="site-search"
        type="search"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={Boolean(shown)}
        aria-controls={listId}
        aria-activedescendant={activeIndex >= 0 ? optionId(activeIndex) : undefined}
        value={text}
        onChange={(event) => {
          setDraft({ base: current, text: event.target.value });
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={close}
        onKeyDown={onKeyDown}
        placeholder={m.search.placeholder}
        aria-keyshortcuts="/"
        className="peer h-11 w-full rounded-lg border border-rule bg-alu pl-10 pr-14 text-base md:pr-24 text-ink placeholder:text-muted focus:border-cobalt focus:bg-white focus:outline-2 focus:outline-cobalt sm:text-sm"
      />
      <svg viewBox="0 0 20 20" aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted">
        <circle cx="9" cy="9" r="6" fill="none" stroke="currentColor" strokeWidth="1.8" />
        <path d="m14 14 4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      <span aria-hidden="true" className="kbd pointer-events-none absolute right-[4.25rem] top-1/2 hidden -translate-y-1/2 peer-focus:invisible md:inline-flex">/</span>
      <button type="submit" className="absolute right-1.5 top-1/2 h-8 -translate-y-1/2 rounded-md px-3 text-sm font-semibold text-cobalt hover:bg-cobalt-wash">
        {m.search.submit}
      </button>

      <p aria-live="polite" className="sr-only">
        {shown ? (items.length ? m.search.suggestionCount(items.length) : m.search.noSuggestions) : ""}
      </p>
      {/* mousedown keeps focus in the input, so a click lands before the list closes on blur. */}
      <div hidden={!shown} onMouseDown={(event) => event.preventDefault()} className="absolute inset-x-0 top-full z-50 mt-1.5 overflow-hidden rounded-lg border border-rule bg-white shadow-lg">
        {shown && items.length === 0 && (
          <p className="px-4 pt-3 text-sm text-muted">{m.search.noMatch(shown.query)}</p>
        )}
        <ul id={listId} role="listbox" aria-label={m.search.suggestions} className="py-1.5">
          {items.map((item, index) => (
            <li
              key={item.id}
              id={optionId(index)}
              role="option"
              aria-selected={index === activeIndex}
              onClick={() => openProduct(item)}
              onMouseEnter={() => shown && setActive({ query: shown.query, index })}
              className={`flex cursor-pointer items-center gap-3 px-3 py-2 ${index === activeIndex ? "bg-cobalt-wash" : ""}`}
            >
              <span aria-hidden="true" className="h-10 w-10 shrink-0 overflow-hidden rounded-md bg-plate">
                <ProductVisual image={item.imageUrl ? { id: item.id, url: item.imageUrl, altText: "", sortOrder: 0 } : undefined} name={item.name} size={80} />
              </span>
              <span className="min-w-0 flex-1 truncate text-sm text-ink-soft">
                <Highlighted text={item.name} query={shown?.query ?? query} />
              </span>
              <PriceTag price={item.priceAmount} compareAt={item.compareAtPriceAmount} size="sm" className="shrink-0 justify-end" />
            </li>
          ))}
          {shown && (
            <li
              id={optionId(items.length)}
              role="option"
              aria-selected={activeIndex === items.length}
              onClick={searchAll}
              onMouseEnter={() => setActive({ query: shown.query, index: items.length })}
              className={`mt-1 cursor-pointer border-t border-rule px-4 py-2.5 text-sm font-semibold text-cobalt ${activeIndex === items.length ? "bg-cobalt-wash" : ""}`}
            >
              {m.search.seeAll(query)}
            </li>
          )}
        </ul>
      </div>
    </form>
  );
}
