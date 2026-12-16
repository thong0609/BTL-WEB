"use client";

import { useState } from "react";
import { useMessages } from "@/i18n/client";
import { hasSpec, type SpecChoice, type SpecFacet } from "@/lib/specs";

const SHOWN = 6;

function FacetGroup({ facet, chosen, onToggle }: { facet: SpecFacet; chosen: SpecChoice[]; onToggle: (key: string, value: string) => void }) {
  const t = useMessages().products;
  const [open, setOpen] = useState(false);
  // A value already chosen stays in view even past the first few.
  const shown = open ? facet.values : facet.values.filter((v, i) => i < SHOWN || hasSpec(chosen, facet.key, v.value));
  const hidden = facet.values.length - shown.length;
  return <fieldset className="border-t border-rule py-4 first:border-t-0 first:pt-0">
    <legend className="float-left mb-2 w-full text-sm font-semibold text-ink">{facet.key}</legend>
    <ul className="clear-both space-y-1.5">
      {shown.map((v) => <li key={v.value}>
        <label className="flex cursor-pointer items-start gap-2.5 text-sm text-ink-soft hover:text-ink">
          <input type="checkbox" checked={hasSpec(chosen, facet.key, v.value)} onChange={() => onToggle(facet.key, v.value)} className="mt-0.5 h-4 w-4 shrink-0 accent-cobalt" />
          <span className="min-w-0 break-words">{v.value}</span>
          <span className="ml-auto pl-2 tabular-nums text-muted">{v.count}</span>
        </label>
      </li>)}
    </ul>
    {(hidden > 0 || open) && facet.values.length > SHOWN && <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="text-link mt-2 text-sm">
      {open ? t.showFewer : t.showMore(hidden)}<span className="sr-only"> {facet.key}</span>
    </button>}
  </fieldset>;
}

/** Checkboxes per specification; on a narrow screen they fold under one button. */
export function SpecFilters({ facets, chosen, onToggle }: { facets: SpecFacet[]; chosen: SpecChoice[]; onToggle: (key: string, value: string) => void }) {
  const t = useMessages().products;
  if (!facets.length) return null;
  const groups = facets.map((facet) => <FacetGroup key={facet.key} facet={facet} chosen={chosen} onToggle={onToggle} />);
  return <aside aria-label={t.specFilters}>
    <details className="group rounded-[10px] border border-rule bg-white lg:hidden">
      <summary className="flex cursor-pointer items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
        {t.specFilters}{chosen.length > 0 && <span className="tabular-nums text-cobalt">{t.chosenCount(chosen.length)}</span>}
      </summary>
      <div className="border-t border-rule px-4 py-4">{groups}</div>
    </details>
    <div className="hidden lg:block">
      <h2 className="mb-4 text-sm font-semibold uppercase tracking-[0.12em] text-muted">{t.specFilters}</h2>
      {groups}
    </div>
  </aside>;
}

/** What is being filtered on, each with a button to take it away. */
export function ChosenSpecs({ chosen, onToggle }: { chosen: SpecChoice[]; onToggle: (key: string, value: string) => void }) {
  const t = useMessages().products;
  if (!chosen.length) return null;
  return <ul aria-label={t.chosenSpecs} className="flex flex-wrap gap-2">
    {chosen.map((c) => <li key={`${c.key}:${c.value}`}>
      <button type="button" onClick={() => onToggle(c.key, c.value)} aria-label={t.removeSpec(c.key, c.value)}
        className="inline-flex items-center gap-1.5 rounded-full border border-cobalt/40 bg-cobalt/5 px-3 py-1 text-sm text-ink hover:border-cobalt">
        <span className="text-muted">{c.key}:</span> {c.value}<span aria-hidden="true" className="text-muted">×</span>
      </button>
    </li>)}
  </ul>;
}
