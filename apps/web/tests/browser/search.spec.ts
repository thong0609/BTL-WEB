import { expect, test, type Page, type Route } from "@playwright/test";

const keyboard = { id: "20000000-0000-4000-8000-000000000001", slug: "ban-phim-co", name: "Bàn phím cơ Keychron K8", priceAmount: "2500000", currency: "VND", imageUrl: null };
const wristRest = { id: "20000000-0000-4000-8000-000000000002", slug: "ke-tay", name: "Bộ kê tay bàn phím gỗ", priceAmount: "300000", currency: "VND", imageUrl: null };

// A product page's first visit compiles the route in the dev server, which can overrun 5s.
const OPEN = { timeout: 20_000 };

function ok(route: Route, json: unknown) { return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } }); }

// The catalog API is faked; only the browser behaviour of the search box is under test.
async function shop(page: Page) {
  const suggestQueries: string[] = [];
  const listSorts: (string | null)[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/products/suggest") {
      const q = url.searchParams.get("q") ?? "";
      suggestQueries.push(q);
      await ok(route, { items: q.includes("ban") ? [keyboard, wristRest] : [] });
      return;
    }
    if (url.pathname === "/api/v1/products") {
      listSorts.push(url.searchParams.get("sort"));
      await ok(route, { items: [], page: 1, pageSize: 16, total: 0 });
      return;
    }
    if (url.pathname === "/api/v1/categories") { await ok(route, { items: [], page: 1, pageSize: 50, total: 0 }); return; }
    await route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "test", requestId: "ui-test" } });
  });
  await page.goto("/products");
  // The list request comes from an effect, so the page is hydrated once it is sent.
  await expect.poll(() => listSorts.length, { timeout: 30_000 }).toBeGreaterThan(0);
  return { suggestQueries, listSorts };
}

function suggestions(page: Page) {
  return page.getByRole("listbox", { name: "Gợi ý sản phẩm" }).getByRole("option");
}

test("typing shows accent-insensitive suggestions once typing pauses, and Enter opens the chosen one", async ({ page }) => {
  const { suggestQueries } = await shop(page);
  const box = page.getByRole("combobox", { name: "Tìm sản phẩm" });
  await box.pressSequentially("ban phim", { delay: 30 });

  const options = suggestions(page);
  await expect(options).toHaveCount(3);
  await expect(options.nth(0)).toContainText("Bàn phím cơ Keychron K8");
  await expect(options.nth(0).locator("mark")).toHaveText(["Bàn", "phím"]);
  await expect(options.nth(2)).toHaveText("Xem tất cả kết quả cho “ban phim”");
  // One request for the finished word, not one per keystroke.
  expect(suggestQueries).toEqual(["ban phim"]);

  await box.press("ArrowDown");
  await expect(options.nth(0)).toHaveAttribute("aria-selected", "true");
  await expect(box).toHaveAttribute("aria-activedescendant", (await options.nth(0).getAttribute("id"))!);
  await box.press("ArrowDown");
  await expect(options.nth(1)).toHaveAttribute("aria-selected", "true");
  await box.press("ArrowUp");
  await box.press("Enter");
  await expect(page).toHaveURL(`/products/${keyboard.slug}`, OPEN);
});

test("Escape closes the list, Enter without a choice searches, and results sort by relevance", async ({ page }) => {
  const { listSorts } = await shop(page);
  const box = page.getByRole("combobox", { name: "Tìm sản phẩm" });
  await box.fill("ban phim");
  await expect(page.getByRole("listbox", { name: "Gợi ý sản phẩm" })).toBeVisible();
  await box.press("Escape");
  await expect(page.getByRole("listbox", { name: "Gợi ý sản phẩm" })).toBeHidden();
  await expect(box).toHaveValue("ban phim");

  await box.press("Enter");
  await expect(page).toHaveURL(/\/products\?q=ban(\+|%20)phim$/);
  await expect(page.getByLabel("Sắp xếp")).toHaveValue("RELEVANCE");
  await expect.poll(() => listSorts.at(-1)).toBe("RELEVANCE");
});

test("a click on a suggestion opens it; no match offers only the full search", async ({ page }) => {
  await shop(page);
  const box = page.getByRole("combobox", { name: "Tìm sản phẩm" });
  await box.fill("zz");
  await expect(page.getByText("Không thấy sản phẩm khớp “zz”.")).toBeVisible();
  await expect(suggestions(page)).toHaveCount(1);

  await box.fill("b");
  await expect(page.getByRole("listbox", { name: "Gợi ý sản phẩm" })).toBeHidden(); // under 2 characters

  await box.fill("ban");
  await suggestions(page).filter({ hasText: "Bộ kê tay" }).click();
  await expect(page).toHaveURL(`/products/${wristRest.slug}`, OPEN);
});
