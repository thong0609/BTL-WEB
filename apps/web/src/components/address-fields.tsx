"use client";

import { useEffect, useId, useState } from "react";
import { filterWards, findPlace, loadDivisions, type Divisions } from "@/lib/divisions";
import { useMessages } from "@/i18n/client";

/** The unit list, loaded once per page; `retry` after a failed load. */
export function useDivisions(): { divisions: Divisions | null; failed: boolean; retry: () => void } {
  const [divisions, setDivisions] = useState<Divisions | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    loadDivisions().then((d) => { if (live) { setDivisions(d); setFailed(false); } }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [attempt]);
  return { divisions, failed, retry: () => { setFailed(false); setAttempt((n) => n + 1); } };
}
export const isWardIn = (d: Divisions | null) => (provinceCode: string, wardCode: string) => !d || findPlace(d, provinceCode, wardCode) !== null;

export type Place = { provinceCode: string; wardCode: string; streetAddress: string };
export type PlaceField = keyof Place;
type Props = {
  value: Place; onChange: (next: Place, field: PlaceField) => void;
  errors: Partial<Record<PlaceField, true>>; units: ReturnType<typeof useDivisions>;
  /** Field ids must differ when two forms are on one page. */
  idPrefix?: string;
};

/** Tỉnh/Thành phố → Phường/Xã → số nhà, đường. The ward list can be narrowed by typing, without accents. */
export function AddressFields({ value, onChange, errors, units, idPrefix }: Props) {
  const m = useMessages();
  const t = m.address;
  const auto = useId();
  const id = (name: string) => `${idPrefix ?? auto}-${name}`;
  const [query, setQuery] = useState("");
  const { divisions, failed, retry } = units;
  const province = divisions?.byCode.get(value.provinceCode) ?? null;
  const all = province?.wards ?? [];
  const shown = filterWards(all, query);
  // The chosen ward stays in the list even when the filter would hide it.
  const chosen = all.find((w) => w.code === value.wardCode);
  const options = chosen && !shown.includes(chosen) ? [chosen, ...shown] : shown;
  const fieldClass = (field: PlaceField) => (errors[field] ? "field border-bad" : "field");
  const described = (field: PlaceField) => (errors[field] ? id(`${field}-error`) : undefined);

  if (failed) return <div className="alert-error" role="alert">{t.unitsFailed} <button type="button" className="text-link" onClick={retry}>{t.retry}</button></div>;
  return <div className="space-y-4">
    <div className="grid gap-4 sm:grid-cols-2">
      <div>
        <label className="field-label" htmlFor={id("province")}>{t.province}</label>
        <select id={id("province")} name="provinceCode" className={fieldClass("provinceCode")} required disabled={!divisions} value={value.provinceCode} aria-invalid={!!errors.provinceCode} aria-describedby={described("provinceCode")}
          onChange={(e) => { setQuery(""); onChange({ ...value, provinceCode: e.target.value, wardCode: "" }, "provinceCode"); }}>
          <option value="">{divisions ? t.chooseProvince : t.loading}</option>
          {divisions?.provinces.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}
        </select>
        {errors.provinceCode && <p id={id("provinceCode-error")} className="mt-1 text-sm text-bad">{m.orders.recipient.provinceCode}</p>}
      </div>
      <div>
        <label className="field-label" htmlFor={id("ward")}>{t.ward}</label>
        {province && all.length > 12 && <input type="search" aria-label={t.wardSearch} placeholder={t.wardSearch} className="field" value={query} onChange={(e) => setQuery(e.target.value)} />}
        <select id={id("ward")} name="wardCode" className={fieldClass("wardCode")} required disabled={!province} value={value.wardCode} aria-invalid={!!errors.wardCode} aria-describedby={described("wardCode")}
          onChange={(e) => onChange({ ...value, wardCode: e.target.value }, "wardCode")}>
          <option value="">{!province ? t.provinceFirst : options.length ? t.chooseWard(options.length) : t.noWard}</option>
          {options.map((w) => <option key={w.code} value={w.code}>{w.name}</option>)}
        </select>
        {errors.wardCode && <p id={id("wardCode-error")} className="mt-1 text-sm text-bad">{m.orders.recipient.wardCode}</p>}
      </div>
    </div>
    <div>
      <label className="field-label" htmlFor={id("street")}>{t.street}</label>
      <input id={id("street")} name="streetAddress" className={fieldClass("streetAddress")} autoComplete="shipping address-line1" required minLength={3} maxLength={300} placeholder={t.streetPlaceholder} value={value.streetAddress} aria-invalid={!!errors.streetAddress} aria-describedby={described("streetAddress")}
        onChange={(e) => onChange({ ...value, streetAddress: e.target.value }, "streetAddress")} />
      {errors.streetAddress && <p id={id("streetAddress-error")} className="mt-1 text-sm text-bad">{m.orders.recipient.streetAddress}</p>}
    </div>
  </div>;
}
