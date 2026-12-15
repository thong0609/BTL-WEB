import { foldVietnamese } from "./search-text";

/**
 * Vietnam's provinces and wards (two levels since 1 July 2025). The list is served as a static
 * file, public/data/vn-divisions.json, identical to the one Order and Identity check codes with
 * (scripts/update_divisions.py writes both).
 */
export type Ward = { code: string; name: string };
export type Province = { code: string; name: string; wards: Ward[] };
export type Divisions = { provinces: Province[]; byCode: Map<string, Province> };

export const DIVISIONS_URL = "/data/vn-divisions.json";

export function parseDivisions(raw: unknown): Divisions {
  const list = (raw as { provinces?: unknown } | null)?.provinces;
  if (!Array.isArray(list) || list.length === 0) throw new Error("INVALID_DIVISIONS");
  const provinces = list.map((p): Province => {
    const row = p as { code?: unknown; name?: unknown; wards?: unknown };
    if (typeof row.code !== "string" || !/^[0-9]{2}$/.test(row.code) || typeof row.name !== "string" || !Array.isArray(row.wards)) throw new Error("INVALID_DIVISIONS");
    const wards = row.wards.map((w): Ward => {
      if (!Array.isArray(w) || typeof w[0] !== "string" || !/^[0-9]{5}$/.test(w[0]) || typeof w[1] !== "string") throw new Error("INVALID_DIVISIONS");
      return { code: w[0], name: w[1] };
    });
    return { code: row.code, name: row.name, wards: sortByName(wards) };
  });
  const sorted = sortByName(provinces);
  return { provinces: sorted, byCode: new Map(sorted.map((p) => [p.code, p])) };
}

/** "Phường", "Xã", "Tỉnh", "Thành phố"… are left out of the order: "Bến Thành" before "Cầu Kho". */
const KIND = /^(thành phố|tỉnh|phường|xã|đặc khu)\s+/i; // i18n-ignore: unit names are data
export function bareName(name: string): string { return name.replace(KIND, ""); }
function sortByName<T extends { name: string }>(items: T[]): T[] {
  return [...items].sort((a, b) => bareName(a.name).localeCompare(bareName(b.name), "vi"));
}

let loading: Promise<Divisions> | null = null;
/** Loaded once per page; a failed load can be retried. */
export function loadDivisions(fetcher: typeof fetch = fetch): Promise<Divisions> {
  loading ??= fetcher(DIVISIONS_URL, { cache: "force-cache" })
    .then((response) => { if (!response.ok) throw new Error("DIVISIONS_UNAVAILABLE"); return response.json(); })
    .then(parseDivisions)
    .catch((error: unknown) => { loading = null; throw error; });
  return loading;
}

/** Wards whose name contains every word typed, ignoring accents and case ("ben thanh"). */
export function filterWards(wards: Ward[], query: string): Ward[] {
  const words = foldVietnamese(query).split(/\s+/).filter(Boolean);
  if (!words.length) return wards;
  return wards.filter((w) => { const name = foldVietnamese(w.name); return words.every((word) => name.includes(word)); });
}

export function findPlace(d: Divisions, provinceCode: string, wardCode: string): { province: Province; ward: Ward } | null {
  const province = d.byCode.get(provinceCode);
  const ward = province?.wards.find((w) => w.code === wardCode);
  return province && ward ? { province, ward } : null;
}

/** As Order writes it on the order: "street, ward, province". */
export function fullAddress(street: string, place: { province: Province; ward: Ward }): string {
  return `${street}, ${place.ward.name}, ${place.province.name}`;
}
