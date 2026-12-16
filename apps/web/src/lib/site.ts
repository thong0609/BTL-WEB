/** Storefront constants shared by the header, footer and home page. Text lives in src/i18n. */
export const SITE_NAME = "Commerce";

/** The admin sidebar, in order. `/admin` itself is the overview. */
export const ADMIN_LINKS = [
  { href: "/admin", key: "overview" },
  { href: "/admin/orders", key: "orders" },
  { href: "/admin/reports", key: "reports" },
  { href: "/admin/products", key: "products" },
  { href: "/admin/categories", key: "categories" },
  { href: "/admin/coupons", key: "coupons" },
  { href: "/admin/reviews", key: "reviews" },
  { href: "/admin/questions", key: "questions" },
  { href: "/admin/inventory", key: "inventory" },
  { href: "/admin/system", key: "system" },
] as const;
export type AdminLink = (typeof ADMIN_LINKS)[number];

/** Whether a sidebar entry is the page being shown: the overview only on /admin itself. */
export function isCurrentAdminLink(href: string, pathname: string): boolean {
  return href === "/admin" ? pathname === "/admin" : pathname === href || pathname.startsWith(`${href}/`);
}

export type Availability = "IN_STOCK" | "OUT_OF_STOCK" | "unknown";

/** Which availability text (src/i18n messages.availability) and colour a product gets. */
export function availabilityLabel(value: string): { key: Availability; tone: "ok" | "out" | "muted" } {
  if (value === "IN_STOCK") return { key: "IN_STOCK", tone: "ok" };
  if (value === "OUT_OF_STOCK") return { key: "OUT_OF_STOCK", tone: "out" };
  return { key: "unknown", tone: "muted" };
}

export type CategoryKind = "mouse" | "keyboard" | "headphones" | "monitor" | "storage" | "laptop" | "box";

const KINDS: [CategoryKind, RegExp][] = [
  ["mouse", /chuot|mouse/],
  ["keyboard", /ban-phim|keyboard/],
  ["headphones", /tai-nghe|headphone|audio|loa/],
  ["monitor", /man-hinh|monitor/],
  ["storage", /luu-tru|ssd|o-cung|the-nho|storage/],
  ["laptop", /laptop/],
];

/** Which illustration a category (slug, or name as a fallback) gets while products have no photo. */
export function categoryKind(text: string | undefined): CategoryKind {
  const key = (text ?? "").toLowerCase();
  return KINDS.find(([, pattern]) => pattern.test(key))?.[0] ?? "box";
}
