import { expect, test, type Page, type Route } from "@playwright/test";

// The catalog API is faked; only how the storefront shows a reduction is under test.

const base = {
  categoryId: "10000000-0000-4000-8000-000000000001",
  description: "",
  specifications: {},
  currency: "VND",
  status: "ACTIVE",
  version: 1,
  images: [],
  availability: "IN_STOCK",
};
const onSale = {
  ...base,
  id: "30000000-0000-4000-8000-000000000001",
  sku: "MS-G102",
  slug: "chuot-g102",
  name: "Chuột Logitech G102",
  priceAmount: "250000",
  compareAtPriceAmount: "300000",
  saleEndsAt: "2027-01-14T00:00:00Z",
};
const regular = {
  ...base,
  id: "30000000-0000-4000-8000-000000000002",
  sku: "KB-K8",
  slug: "ban-phim-k8",
  name: "Bàn phím Keychron K8",
  priceAmount: "2500000",
  compareAtPriceAmount: null,
  saleEndsAt: null,
};

function ok(route: Route, json: unknown) {
  return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } });
}

async function shop(page: Page) {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/products") return ok(route, { items: [onSale, regular], page: 1, pageSize: 16, total: 2 });
    if (path === `/api/v1/products/${onSale.id}`) return ok(route, onSale);
    if (path === "/api/v1/products/suggest") {
      const { id, slug, name, priceAmount, compareAtPriceAmount, currency } = onSale;
      return ok(route, { items: [{ id, slug, name, priceAmount, compareAtPriceAmount, currency, imageUrl: null }] });
    }
    if (path === "/api/v1/categories") return ok(route, { items: [], page: 1, pageSize: 50, total: 0 });
    return route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "test", requestId: "ui-test" } });
  });
}

function card(page: Page, name: string) {
  return page.getByRole("link").filter({ has: page.getByRole("heading", { name }) });
}

test("a product on sale shows the crossed-out earlier price and the percent; a regular one does not", async ({ page }) => {
  await shop(page);
  await page.goto("/products");
  const sale = card(page, onSale.name);
  await expect(sale.locator("s")).toHaveText(/300\.000/, { timeout: 30_000 });
  await expect(sale.getByText("-16%")).toBeVisible();
  await expect(sale.getByText("Giảm 16%")).toHaveCount(1); // read out by screen readers
  const plain = card(page, regular.name);
  await expect(plain).toContainText("2.500.000");
  await expect(plain.locator("s")).toHaveCount(0);
});

test("the product page and the suggestions show the same reduction", async ({ page }) => {
  await shop(page);
  await page.goto(`/products/${onSale.id}`);
  await expect(page.getByRole("heading", { name: onSale.name })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main s")).toHaveText(/300\.000/);
  await expect(page.getByText("Giá gạch ngang là giá thấp nhất của sản phẩm trong 30 ngày trước khi giảm.")).toBeVisible();

  await page.goto("/products");
  await page.getByRole("combobox", { name: "Tìm sản phẩm" }).fill("chuot");
  const option = page.getByRole("listbox", { name: "Gợi ý sản phẩm" }).getByRole("option").first();
  await expect(option).toContainText("-16%", { timeout: 10_000 });
});
