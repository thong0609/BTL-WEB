import { expect, test, type Page, type Route } from "@playwright/test";

const CAT = { id: "10000000-0000-4000-8000-000000000002", slug: "chuot", name: "Chuột", parentId: null, description: null, sortOrder: 0 };
const item = (n: number, name: string) => ({ id: `40000000-0000-4000-8000-00000000000${n}`, sku: `SF-${n}`, slug: `chuot-${n}`, name, categoryId: CAT.id, description: "",
  specifications: {}, priceAmount: "300000", compareAtPriceAmount: null, saleEndsAt: null, currency: "VND", status: "ACTIVE", version: 1, availability: "IN_STOCK", images: [] });
const FACETS = [
  { key: "Kết nối", values: [{ value: "Bluetooth", count: 2 }, { value: "USB", count: 1 }] },
  { key: "DPI", values: Array.from({ length: 8 }, (_, i) => ({ value: String(800 * (i + 1)), count: 1 })) },
];

function ok(route: Route, json: unknown) { return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } }); }

async function shop(page: Page, { facetsUp = true } = {}) {
  const lists: URLSearchParams[] = [];
  const facetAsks: URLSearchParams[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/products/facets") {
      facetAsks.push(url.searchParams);
      return facetsUp ? ok(route, { items: FACETS }) : route.fulfill({ status: 503, json: { code: "DEPENDENCY_UNAVAILABLE", message: "t", requestId: "t" } });
    }
    if (url.pathname === "/api/v1/products") {
      lists.push(url.searchParams);
      const items = url.searchParams.getAll("spec").includes("Kết nối:Bluetooth") ? [item(1, "Chuột Bluetooth")] : [item(1, "Chuột Bluetooth"), item(2, "Chuột dây USB")];
      return ok(route, { items, page: 1, pageSize: 16, total: items.length });
    }
    if (url.pathname === "/api/v1/categories") return ok(route, { items: [CAT], page: 1, pageSize: 100, total: 1 });
    if (url.pathname === "/api/v1/reviews/summary") return ok(route, { items: [] });
    return route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "t", requestId: "t" } });
  });
  await page.goto(`/products?category=${CAT.id}&page=2`);
  await expect.poll(() => lists.length, { timeout: 30_000 }).toBeGreaterThan(0);
  return { lists, facetAsks };
}

const filters = (page: Page) => page.getByRole("complementary", { name: "Lọc theo thông số" });

test("ticking a value filters the list, is kept in the address and can be taken away", async ({ page }) => {
  const { lists, facetAsks } = await shop(page);
  expect(facetAsks[0].get("categoryId")).toBe(CAT.id);
  const bluetooth = filters(page).getByRole("group", { name: "Kết nối" }).getByRole("checkbox", { name: /Bluetooth/ });
  await bluetooth.check();
  await expect(page).toHaveURL(/spec=K%E1%BA%BFt\+n%E1%BB%91i%3ABluetooth/);
  await expect(page).not.toHaveURL(/page=2/);
  await expect.poll(() => lists.at(-1)?.getAll("spec")).toEqual(["Kết nối:Bluetooth"]);
  await expect(page.getByText("1 sản phẩm")).toBeVisible();
  // Choosing a spec does not ask for the values again.
  expect(facetAsks).toHaveLength(1);

  await filters(page).getByRole("checkbox", { name: /USB/ }).check();
  await filters(page).getByRole("group", { name: "DPI" }).getByRole("checkbox", { name: /^1600/ }).check();
  await expect.poll(() => lists.at(-1)?.getAll("spec")).toEqual(["Kết nối:Bluetooth", "Kết nối:USB", "DPI:1600"]);

  const chosen = page.getByRole("list", { name: "Đang lọc theo" });
  await chosen.getByRole("button", { name: "Bỏ lọc Kết nối: USB" }).click();
  await expect.poll(() => lists.at(-1)?.getAll("spec")).toEqual(["Kết nối:Bluetooth", "DPI:1600"]);
  await expect(filters(page).getByRole("checkbox", { name: /USB/ })).not.toBeChecked();

  await page.reload();
  await expect(filters(page).getByRole("checkbox", { name: /Bluetooth/ })).toBeChecked({ timeout: 30_000 });
  await page.getByRole("button", { name: "Xóa bộ lọc" }).first().click();
  await expect(page).toHaveURL(/\/products$/);
  await expect(chosen).toHaveCount(0);
});

test("long lists show six values until asked for more", async ({ page }) => {
  await shop(page);
  const dpi = filters(page).getByRole("group", { name: "DPI" });
  await expect(dpi.getByRole("checkbox")).toHaveCount(6, { timeout: 30_000 });
  await dpi.getByRole("button", { name: "Xem thêm 2 DPI" }).click();
  await expect(dpi.getByRole("checkbox")).toHaveCount(8);
  await dpi.getByRole("checkbox", { name: /^6400/ }).check();
  await dpi.getByRole("button", { name: "Thu gọn DPI" }).click();
  // The chosen value stays in view.
  await expect(dpi.getByRole("checkbox")).toHaveCount(7);
});

test("without facets the list still works and a chosen spec can be removed", async ({ page }) => {
  await page.route("**/api/v1/products/facets*", (route) => route.fulfill({ status: 503, json: { code: "DEPENDENCY_UNAVAILABLE", message: "t", requestId: "t" } }));
  const { lists } = await shop(page, { facetsUp: false });
  await expect(page.getByRole("link", { name: /Chuột dây USB/ })).toBeVisible({ timeout: 30_000 });
  await expect(filters(page)).toHaveCount(0);
  await page.goto(`/products?spec=${encodeURIComponent("Kết nối:Bluetooth")}`);
  await expect.poll(() => lists.at(-1)?.getAll("spec")).toEqual(["Kết nối:Bluetooth"]);
  await page.getByRole("button", { name: "Bỏ lọc Kết nối: Bluetooth" }).click();
  await expect.poll(() => lists.at(-1)?.getAll("spec")).toEqual([]);
});
