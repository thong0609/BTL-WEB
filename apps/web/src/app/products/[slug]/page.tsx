import type { Metadata } from "next";
import { notFound, permanentRedirect } from "next/navigation";
import { ProductDetail } from "@/components/product-detail";
import { getLocale, getMessages } from "@/i18n/server";
import { loadProduct, loadRating } from "@/lib/server-catalog";
import { jsonLdText, metaDescription, productJsonLd, productParam, productPath, siteOrigin } from "@/lib/seo";
import { SITE_NAME } from "@/lib/site";

type Props = { params: Promise<{ slug: string }> };

// Rendered on the server so search engines read the product (SEO). If the gateway does not
// answer, the page renders without it and the browser loads the product, as it always did.
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const loaded = await loadProduct(slug);
  const m = await getMessages();
  if (loaded.kind !== "found") return loaded.kind === "missing" ? { title: m.product.notFound, robots: { index: false } } : {};
  const { product } = loaded;
  const origin = siteOrigin();
  const url = new URL(productPath(product), origin).toString();
  const description = metaDescription(product.description, m.meta.description);
  const images = product.images.slice(0, 4).map((image) => ({ url: new URL(image.url, origin).toString(), alt: image.altText ?? product.name }));
  return {
    title: product.name,
    description,
    alternates: { canonical: url },
    openGraph: { type: "website", url, title: product.name, description, siteName: SITE_NAME, locale: (await getLocale()) === "vi" ? "vi_VN" : "en_US", images },
    twitter: { card: images.length ? "summary_large_image" : "summary", title: product.name, description },
  };
}

export default async function ProductPage({ params }: Props) {
  const { slug } = await params;
  const loaded = await loadProduct(slug);
  if (loaded.kind === "missing") notFound();
  if (loaded.kind === "unavailable") {
    const named = productParam(slug);
    if (!named) notFound();
    return <ProductDetail lookup={named} />;
  }
  const { product } = loaded;
  // An older link (the id, or a slug the product had): move to the current address for good.
  if (slug !== product.slug) permanentRedirect(productPath(product));
  const rating = await loadRating(product.id);
  return <>
    <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdText(productJsonLd(product, siteOrigin(), rating)) }} />
    <ProductDetail initial={product} lookup={{ kind: "slug", value: product.slug }} />
  </>;
}
