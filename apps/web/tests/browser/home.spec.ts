import { expect, test, type Page, type Route } from "@playwright/test";

const CAT = { id: "10000000-0000-4000-8000-000000000001", slug: "ban-phim", name: "Bàn phím", parentId: null, description: null, sortOrder: 0 };
function product(n: number, name: string, extra: Record<string, unknown> = {}) {
  return { id: `30000000-0000-4000-8000-00000000000${n}`, sku: `HM-${n}`, slug: `san-pham-${n}`, name, categoryId: CAT.id, description: "", specifications: {},
    priceAmount: "500000", compareAtPriceAmount: null, saleEndsAt: null, currency: "VND", status: "ACTIVE", version: 1, availability: "IN_STOCK", images: [], isFeatured: false, ...extra };
}
const FEATURED = product(1, "Chuột nổi bật", { isFeatured: true });
const BEST = product(2, "Bàn phím bán chạy");
const SEEN = product(3, "Tai nghe đã xem");
const GONE = product(4, "Hàng đã ngừng bán", { status: "DISCONTINUED" });
const ALL = [FEATURED, BEST, SEEN, GONE];

function ok(route: Route, json: unknown) { return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } }); }

async function home(page: Page, { recent = [] as string[], best = true } = {}) {
  await page.addInitScript((ids) => { window.localStorage.setItem("commerce.recent.v1", JSON.stringify(ids)); }, recent);
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (path === "/api/v1/products") {
      const items = url.searchParams.get("featured") === "true" ? [FEATURED] : [FEATURED, BEST, SEEN];
      return ok(route, { items, page: 1, pageSize: 48, total: items.length });
    }
    if (path === "/api/v1/categories") return ok(route, { items: [CAT], page: 1, pageSize: 100, total: 1 });
    if (path === "/api/v1/best-sellers") {
      return best ? ok(route, { days: 30, productIds: [BEST.id, GONE.id] }) : route.fulfill({ status: 503, json: { code: "DEPENDENCY_UNAVAILABLE", message: "test", requestId: "t" } });
    }
    const one = ALL.find((p) => path === `/api/v1/products/${p.id}`);
    if (one) return ok(route, one);
    if (path === "/api/v1/reviews/summary") return ok(route, { items: [] });
    return route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "test", requestId: "t" } });
  });
  await page.goto("/");
}

const shelf = (page: Page, name: string) => page.getByRole("region", { name, exact: true });

test("the home page shows featured, best sellers and what this browser viewed, leaving out unsold products", async ({ page }) => {
  await home(page, { recent: [SEEN.id, GONE.id, "not-an-id"] });
  await expect(shelf(page, "Nổi bật").getByRole("link", { name: /Chuột nổi bật/ })).toBeVisible({ timeout: 30_000 });
  await expect(shelf(page, "Bán chạy").getByRole("link", { name: /Bàn phím bán chạy/ })).toBeVisible();
  await expect(shelf(page, "Bán chạy")).not.toContainText("Hàng đã ngừng bán");
  await expect(shelf(page, "Bạn đã xem gần đây").getByRole("link", { name: /Tai nghe đã xem/ })).toBeVisible();
  await expect(shelf(page, "Bạn đã xem gần đây")).not.toContainText("Hàng đã ngừng bán");
  // The category shelves are still there.
  await expect(shelf(page, "Bàn phím")).toBeVisible();
});

test("a shelf without products, or whose source is down, is not shown", async ({ page }) => {
  await home(page, { best: false });
  await expect(shelf(page, "Nổi bật")).toBeVisible({ timeout: 30_000 });
  await expect(shelf(page, "Bàn phím")).toBeVisible();
  await expect(shelf(page, "Bán chạy")).toHaveCount(0);
  await expect(shelf(page, "Bạn đã xem gần đây")).toHaveCount(0);
});

test("opening a product puts it first among recently viewed", async ({ page }) => {
  await home(page, { recent: [SEEN.id] });
  await page.route(`**/api/v1/products/by-slug/${BEST.slug}`, (route) => ok(route, BEST));
  await shelf(page, "Bán chạy").getByRole("link", { name: /Bàn phím bán chạy/ }).first().click({ timeout: 30_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Bàn phím bán chạy" })).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => page.evaluate(() => window.localStorage.getItem("commerce.recent.v1"))).toBe(JSON.stringify([BEST.id, SEEN.id]));
});

test("the promotion banner can be paused and moved by hand", async ({ page }) => {
  await home(page);
  const banner = page.getByRole("region", { name: "Khuyến mãi" });
  await expect(banner.getByRole("heading", { name: "Kiểm tra hàng rồi mới trả tiền" })).toBeVisible({ timeout: 30_000 });
  await banner.getByRole("button", { name: "Tạm dừng" }).click();
  await expect(banner.getByRole("button", { name: "Chạy tiếp" })).toBeVisible();
  await banner.getByRole("button", { name: "Xem khuyến mãi 2" }).click();
  await expect(banner.getByRole("group", { name: "2 / 3" })).toBeVisible();
  await expect(banner.getByRole("heading", { name: "Bàn phím cơ cho mọi kiểu gõ" })).toBeVisible();
  await expect(banner.getByRole("button", { name: "Xem khuyến mãi 2" })).toHaveAttribute("aria-current", "true");
  await expect(banner.getByRole("link", { name: "Xem bàn phím" })).toHaveAttribute("href", "/products?q=ban%20phim");
});

test("with less motion asked for, the banner does not turn by itself", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.clock.install();
  await home(page);
  const banner = page.getByRole("region", { name: "Khuyến mãi" });
  await expect(banner.getByRole("heading", { name: "Kiểm tra hàng rồi mới trả tiền" })).toBeVisible({ timeout: 30_000 });
  await expect(banner.getByRole("button", { name: "Tạm dừng" })).toHaveCount(0);
  await page.clock.runFor(20_000);
  await expect(banner.getByRole("group", { name: "1 / 3" })).toBeVisible();
});

test("the banner turns every six seconds, but not while pointed at", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.clock.install();
  await home(page);
  const banner = page.getByRole("region", { name: "Khuyến mãi" });
  await expect(banner.getByRole("button", { name: "Tạm dừng" })).toBeVisible({ timeout: 30_000 });
  await page.clock.runFor(6_500);
  await expect(banner.getByRole("group", { name: "2 / 3" })).toBeVisible();
  await banner.getByRole("group").hover();
  await page.clock.runFor(20_000);
  await expect(banner.getByRole("group", { name: "2 / 3" })).toBeVisible();
});

test("the header's category menu lists every category and closes with Escape or a click elsewhere", async ({ page }) => {
  await home(page);
  const open = page.getByRole("banner").getByRole("button", { name: "Danh mục" });
  await expect(open).toHaveAttribute("aria-expanded", "false", { timeout: 30_000 });
  await open.click();
  await expect(open).toHaveAttribute("aria-expanded", "true");
  const panel = page.locator(`#${await open.getAttribute("aria-controls")}`);
  await expect(panel.getByRole("link", { name: "Bàn phím" })).toHaveAttribute("href", `/products?category=${CAT.id}`);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(open).toBeFocused();
  await open.click();
  await page.getByRole("heading", { name: "Nổi bật", exact: true }).click();
  await expect(panel).toBeHidden();
});
