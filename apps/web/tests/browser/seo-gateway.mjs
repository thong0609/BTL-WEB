// Test-only stand-in for the gateway, for what the Next server reads while rendering (SEO).
// Browser requests are faked by each spec; anything this file does not know answers 503,
// which the pages treat as "gateway down" and load in the browser instead.
import { createServer } from "node:http";

const PRODUCT = {
  id: "70000000-0000-4000-8000-000000000001", sku: "KB-SEO-01", slug: "ban-phim-co-seo", name: "Bàn phím cơ SEO <K2>",
  categoryId: "10000000-0000-4000-8000-000000000001", description: "Bàn phím cơ 75%, switch đỏ, kết nối Bluetooth và USB-C.",
  specifications: { "Kết nối": "Bluetooth, USB-C" }, priceAmount: "1890000", compareAtPriceAmount: null, saleEndsAt: null,
  currency: "VND", status: "ACTIVE", version: 3, availability: "IN_STOCK",
  images: [{ id: "70000000-0000-4000-8000-0000000000aa", url: "/api/v1/catalog/images/70000000-0000-4000-8000-000000000001/70000000-0000-4000-8000-0000000000aa.png", altText: "Bàn phím nhìn từ trên", sortOrder: 0 }],
};
const SUMMARY = { productId: PRODUCT.id, count: 4, average: "4.8", distribution: [0, 0, 0, 1, 3] };

const json = (res, status, body) => { res.writeHead(status, { "Content-Type": "application/json" }); res.end(JSON.stringify(body)); };

createServer((req, res) => {
  const url = new URL(req.url ?? "/", "http://stub");
  const path = url.pathname;
  if (path === `/api/v1/products/by-slug/${PRODUCT.slug}` || path === "/api/v1/products/by-slug/ban-phim-co-cu" || path === `/api/v1/products/${PRODUCT.id}`) return json(res, 200, PRODUCT);
  if (path === "/api/v1/products/by-slug/khong-co-san-pham") return json(res, 404, { code: "NOT_FOUND", message: "stub", requestId: "stub" });
  if (path === "/api/v1/reviews/summary" && url.searchParams.get("productId") === PRODUCT.id) return json(res, 200, { items: [SUMMARY] });
  if (path === "/api/v1/products" && url.searchParams.get("pageSize") === "100") return json(res, 200, { items: [PRODUCT], page: 1, pageSize: 100, total: 1 });
  return json(res, 503, { code: "DEPENDENCY_UNAVAILABLE", message: "stub", requestId: "stub" });
}).listen(3192, "127.0.0.1");
