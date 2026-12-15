import { expect, test } from "@playwright/test";

// The Next server reads the product from tests/browser/seo-gateway.mjs while rendering, so
// these check the HTML a search engine gets: no browser-side API call is involved.
const ID = "70000000-0000-4000-8000-000000000001";
const SITE = "https://shop.example.test";

test("SEO1 a product page arrives rendered, with its description, canonical link and Product data", async ({ request }) => {
  const response = await request.get("/products/ban-phim-co-seo");
  expect(response.status()).toBe(200);
  const html = await response.text();
  expect(html).toContain("<title>Bàn phím cơ SEO &lt;K2&gt; | Commerce</title>");
  expect(html).toContain('<meta name="description" content="Bàn phím cơ 75%, switch đỏ, kết nối Bluetooth và USB-C."/>');
  expect(html).toContain(`<link rel="canonical" href="${SITE}/products/ban-phim-co-seo"/>`);
  expect(html).toContain(`<meta property="og:image" content="${SITE}/api/v1/catalog/images/`);
  expect(html).toMatch(/<h1[^>]*>Bàn phím cơ SEO &lt;K2&gt;<\/h1>/);

  const raw = html.match(/<script type="application\/ld\+json">(.*?)<\/script>/)?.[1];
  expect(raw).toBeTruthy();
  expect(raw).not.toContain("<K2>"); // escaped, so it cannot end the script early
  const data = JSON.parse(raw!);
  expect(data).toMatchObject({
    "@type": "Product", name: "Bàn phím cơ SEO <K2>", sku: "KB-SEO-01", url: `${SITE}/products/ban-phim-co-seo`,
    offers: { "@type": "Offer", price: "1890000", priceCurrency: "VND", availability: "https://schema.org/InStock" },
    aggregateRating: { ratingValue: "4.8", reviewCount: 4 },
  });
});

test("SEO2 an id link and a slug the product had move for good to its address; an unknown one is a 404", async ({ request }) => {
  for (const old of [`/products/${ID}`, "/products/ban-phim-co-cu"]) {
    const moved = await request.get(old, { maxRedirects: 0 });
    expect(moved.status()).toBe(308);
    expect(moved.headers().location).toBe("/products/ban-phim-co-seo");
  }
  for (const missing of ["/products/khong-co-san-pham", "/products/Not_A_Slug"]) {
    const response = await request.get(missing);
    expect(response.status()).toBe(404);
    expect(await response.text()).toContain('<meta name="robots" content="noindex"/>');
  }
});

test("SEO3 the sitemap lists the products and robots.txt keeps private pages out", async ({ request }) => {
  const sitemap = await (await request.get("/sitemap.xml")).text();
  expect(sitemap).toContain(`<loc>${SITE}/</loc>`);
  expect(sitemap).toContain(`<loc>${SITE}/products/ban-phim-co-seo</loc>`);
  const robots = await (await request.get("/robots.txt")).text();
  for (const path of ["/admin", "/account", "/checkout", "/orders", "/api/"]) expect(robots).toContain(`Disallow: ${path}`);
  expect(robots).toContain(`Sitemap: ${SITE}/sitemap.xml`);
});

test("SEO4 when the gateway does not answer the server, the browser loads the product and shows its address", async ({ page }) => {
  const product = { id: "70000000-0000-4000-8000-000000000002", sku: "MS-1", slug: "chuot-moi", name: "Chuột mới", categoryId: "10000000-0000-4000-8000-000000000001", description: "", specifications: {}, priceAmount: "150000", currency: "VND", status: "ACTIVE", version: 1, images: [], availability: "IN_STOCK" };
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/v1/products/${product.id}`) return route.fulfill({ status: 200, json: product });
    return route.fulfill({ status: 404, json: { code: "NOT_FOUND", message: "test", requestId: "ui-test" } });
  });
  await page.goto(`/products/${product.id}`);
  await expect(page.getByRole("heading", { name: "Chuột mới", level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page).toHaveURL("/products/chuot-moi");
});
