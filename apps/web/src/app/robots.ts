import type { MetadataRoute } from "next";
import { PRIVATE_PATHS, siteOrigin } from "@/lib/seo";

export const dynamic = "force-dynamic";

/** Search engines read the shop, not accounts, orders or the admin area (SEO). */
export default function robots(): MetadataRoute.Robots {
  const origin = siteOrigin();
  return {
    rules: { userAgent: "*", allow: "/", disallow: [...PRIVATE_PATHS, "/api/"] },
    sitemap: new URL("/sitemap.xml", origin).toString(),
  };
}
