/** Storefront constants shared by the header, footer and home page. */
export const SITE_NAME = "Commerce";
export const SITE_TAGLINE = "Phụ kiện máy tính chính hãng";

export const ADMIN_LINKS = [
  { href: "/admin/orders", label: "Đơn hàng" },
  { href: "/admin/products", label: "Sản phẩm" },
  { href: "/admin/categories", label: "Danh mục" },
  { href: "/admin/inventory", label: "Tồn kho" },
  { href: "/admin", label: "Hệ thống" },
] as const;

export function availabilityLabel(value: string): { text: string; tone: "ok" | "out" | "muted" } {
  if (value === "IN_STOCK") return { text: "Còn hàng", tone: "ok" };
  if (value === "OUT_OF_STOCK") return { text: "Hết hàng", tone: "out" };
  return { text: "Liên hệ", tone: "muted" };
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
