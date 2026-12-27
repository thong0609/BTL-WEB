import type { MetadataRoute } from "next";
import { loadAllProducts } from "@/lib/server-catalog";
import { productPath, siteOrigin } from "@/lib/seo";
import { POLICY_SLUGS } from "@/i18n/messages/policies";

// Read when asked, not at build time: products change without a new build.
export const dynamic = "force-dynamic";

/** The shop's public pages: home, the product list and every product on sale (SEO). */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const origin = siteOrigin();
  const at = (path: string) => new URL(path, origin).toString();
  const products = (await loadAllProducts()) ?? [];
  return [
    { url: at("/"), changeFrequency: "daily", priority: 1 },
    { url: at("/products"), changeFrequency: "daily", priority: 0.8 },
    ...POLICY_SLUGS.map((slug) => ({ url: at(`/policies/${slug}`), changeFrequency: "monthly" as const, priority: 0.3 })),
    { url: at("/image-credits"), changeFrequency: "monthly", priority: 0.1 },
    ...products.map((product) => ({ url: at(productPath(product)), changeFrequency: "weekly" as const, priority: 0.6 })),
  ];
}
