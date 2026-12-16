import { expect, test, type Page, type Route } from "@playwright/test";

// The product itself comes from tests/browser/seo-gateway.mjs (server rendering); its shelves
// are asked for by the browser and faked here.
const ID = "70000000-0000-4000-8000-000000000001";
const CAT = "10000000-0000-4000-8000-000000000001";
const item = (n: number, name: string, status = "ACTIVE") => ({ id: `71000000-0000-4000-8000-00000000000${n}`, sku: `RL-${n}`, slug: `lien-quan-${n}`, name, categoryId: CAT,
  description: "", specifications: {}, priceAmount: "490000", compareAtPriceAmount: null, saleEndsAt: null, currency: "VND", status, version: 1, availability: "IN_STOCK", images: [] });
const WRIST = item(1, "Kê tay gỗ");
const CAPS = item(2, "Bộ keycap PBT");
const SIMILAR = item(3, "Bàn phím cơ 65%");
const GONE = item(4, "Hàng ngừng bán", "DISCONTINUED");

function ok(route: Route, json: unknown) { return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } }); }

async function open(page: Page, { together = true, related = true } = {}) {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/v1/products/${ID}/bought-together`) {
      return together ? ok(route, { days: 180, productIds: [WRIST.id, GONE.id, CAPS.id] }) : route.fulfill({ status: 503, json: { code: "DEPENDENCY_UNAVAILABLE", message: "t", requestId: "t" } });
    }
    if (path === `/api/v1/products/${ID}/related`) return ok(route, { items: related ? [CAPS, SIMILAR] : [] });
    const one = [WRIST, CAPS, SIMILAR, GONE].find((p) => path === `/api/v1/products/${p.id}`);
    if (one) return ok(route, one);
    if (path === "/api/v1/categories") return ok(route, { items: [{ id: CAT, slug: "ban-phim", name: "Bàn phím", parentId: null, description: null, sortOrder: 0 }], page: 1, pageSize: 100, total: 1 });
    if (path.startsWith("/api/v1/products/") && path.endsWith("/reviews")) return ok(route, { summary: { productId: ID, count: 0, average: null, distribution: [0, 0, 0, 0, 0] }, items: [], page: 1, pageSize: 10, total: 0 });
    if (path === "/api/v1/reviews/summary") return ok(route, { items: [] });
    return route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "t", requestId: "t" } });
  });
  await page.goto("/products/ban-phim-co-seo");
}

const shelf = (page: Page, name: string) => page.getByRole("region", { name, exact: true });

test("a product shows what is bought with it, then similar products, each once and on sale", async ({ page }) => {
  await open(page);
  const together = shelf(page, "Thường được mua cùng");
  await expect(together.getByRole("link")).toHaveCount(2, { timeout: 30_000 });
  await expect(together.getByRole("link").nth(0)).toContainText("Kê tay gỗ");
  await expect(together.getByRole("link").nth(1)).toContainText("Bộ keycap PBT");
  await expect(together).not.toContainText("Hàng ngừng bán");
  // The keycaps are already above, so only the other one is similar.
  const similar = shelf(page, "Sản phẩm tương tự");
  await expect(similar.getByRole("link")).toHaveCount(1);
  await expect(similar.getByRole("link")).toContainText("Bàn phím cơ 65%");
  await expect(similar.getByRole("link")).toHaveAttribute("href", "/products/lien-quan-3");
});

test("an empty or failing shelf is not shown, and the page still works", async ({ page }) => {
  await open(page, { together: false, related: false });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Đánh giá của khách hàng" })).toBeVisible({ timeout: 30_000 });
  await expect(shelf(page, "Thường được mua cùng")).toHaveCount(0);
  await expect(shelf(page, "Sản phẩm tương tự")).toHaveCount(0);
});
