import { expect, test, type Page, type Route } from "@playwright/test";

const mouse = {
  id: "20000000-0000-4000-8000-000000000011",
  sku: "MOUSE-1",
  name: "Chuột không dây",
  slug: "chuot-khong-day",
  categoryId: "10000000-0000-4000-8000-000000000001",
  priceAmount: "1234567",
  currency: "VND",
  status: "ACTIVE",
  availability: "IN_STOCK",
  images: [],
};

function ok(route: Route, json: unknown) {
  return route.fulfill({ status: 200, json, headers: { "Cache-Control": "no-store" } });
}

// Catalog is faked; only the language choice is under test.
async function shop(page: Page) {
  let lists = 0;
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/products") {
      lists += 1;
      await ok(route, { items: [mouse], page: 1, pageSize: 16, total: 1 });
      return;
    }
    if (url.pathname === "/api/v1/categories") {
      await ok(route, { items: [], page: 1, pageSize: 50, total: 0 });
      return;
    }
    await route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "test", requestId: "ui-test" } });
  });
  await page.goto("/products");
  // The list request comes from an effect, so the page is hydrated once it is sent.
  await expect.poll(() => lists, { timeout: 30_000 }).toBeGreaterThan(0);
}

test.describe("Vietnamese browser", () => {
  test.use({ locale: "vi-VN" });

  test("starts in Vietnamese and switches to English without leaving the page", async ({ page }) => {
    await shop(page);
    await expect(page.locator("html")).toHaveAttribute("lang", "vi");
    await expect(page.getByRole("heading", { name: "Tất cả sản phẩm" })).toBeVisible();
    await expect(page.getByText("1.234.567")).toBeVisible();

    await page.evaluate(() => sessionStorage.setItem("probe", "kept"));
    await page.getByRole("button", { name: "English" }).click();

    await expect(page.getByRole("heading", { name: "All products" })).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("button", { name: "English" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("₫1,234,567")).toBeVisible();
    await expect(page.getByText("1 product", { exact: true })).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/products");
    expect(await page.evaluate(() => sessionStorage.getItem("probe"))).toBe("kept");

    // The choice is a cookie, so a reload (server render) keeps it.
    await page.reload();
    await expect(page.getByRole("heading", { name: "All products" })).toBeVisible();

    await page.getByRole("button", { name: "Tiếng Việt" }).click();
    await expect(page.getByRole("heading", { name: "Tất cả sản phẩm" })).toBeVisible();
  });
});

test.describe("English browser", () => {
  test.use({ locale: "en-US" });

  test("starts in English when no language was chosen", async ({ page }) => {
    await shop(page);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { name: "All products" })).toBeVisible();
    await expect(page.getByRole("link", { name: "My orders" }).first()).toBeVisible();
  });

  test("sign-in form, its checks and the server's refusal are in English", async ({ page }) => {
    await page.route("**/api/v1/**", async (route) => {
      // Refresh: no session. Login: wrong password, with server text that must not be shown.
      await route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "server says no", requestId: "ui-test" } });
    });
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await expect(page).toHaveTitle(/^Sign in \|/);

    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText("Please fill this in.").first()).toBeVisible();

    await page.getByLabel("Email").fill("someone@example.com");
    await page.getByLabel("Password").fill("not-the-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText("Wrong email or password.")).toBeVisible();
    await expect(page.getByText("server says no")).toHaveCount(0);

    // The message already on screen follows a language switch.
    await page.getByRole("button", { name: "Tiếng Việt" }).click();
    await expect(page.getByText("Email hoặc mật khẩu không đúng.")).toBeVisible();
  });
});
