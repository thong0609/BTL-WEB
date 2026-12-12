import { expect, test, type Route } from "@playwright/test";

// Admin catalog pages in English. The API is faked; only the wording is under test.

const product = {
  id: "20000000-0000-4000-8000-000000000011",
  sku: "MOUSE-1",
  name: "Wireless mouse",
  slug: "wireless-mouse",
  categoryId: "10000000-0000-4000-8000-000000000001",
  priceAmount: "1234567",
  currency: "VND",
  status: "ACTIVE",
  availability: "IN_STOCK",
  version: 3,
  images: [],
};

function ok(route: Route, json: unknown, status = 200) {
  return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });
}

test.use({ locale: "en-US" });

test("admin product list is in English, and a failure keeps the server's detail for the admin", async ({ page }) => {
  let failList = false;
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/auth/refresh") {
      await ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000001", email: "admin@example.test", fullName: "Admin", role: "ADMIN", status: "ACTIVE" } });
      return;
    }
    if (path === "/api/v1/admin/products") {
      if (failList) await ok(route, { code: "INTERNAL_ERROR", message: "database is down", requestId: "ui-test" }, 500);
      else await ok(route, { items: [product], page: 1, pageSize: 15, total: 1 });
      return;
    }
    if (path === "/api/v1/admin/categories" || path === "/api/v1/categories") {
      await ok(route, { items: [], page: 1, pageSize: 100, total: 0 });
      return;
    }
    await ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
  });

  await page.goto("/admin/products");
  await expect(page.getByRole("heading", { name: "Product administration" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Product name" })).toBeVisible();
  await expect(page.getByText("₫1,234,567")).toBeVisible();
  await expect(page.getByRole("link", { name: "Edit" })).toBeVisible();

  failList = true;
  await page.getByRole("button", { name: "Reload" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Error:" })).toHaveText("Error: Could not load the products. (Details: database is down)");
});

test("inventory preview is in English, including the adjust dialog and the movement history", async ({ page }) => {
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({ status: 401, json: { code: "AUTH_INVALID", message: "test", requestId: "ui-test" } }),
  );
  await page.goto("/admin/inventory?preview=1");
  await expect(page).toHaveTitle(/^Inventory \|/);
  await expect(page.getByRole("heading", { level: 1, name: /Inventory/ })).toBeVisible();
  await expect(page.getByText("Using sample data. Changes only affect this session.")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Available" })).toBeVisible();

  await page.getByRole("button", { name: /^Adjust / }).first().click();
  await expect(page.getByRole("heading", { name: "Adjust stock" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  await page.getByRole("button", { name: /^History of / }).first().click();
  await expect(page.getByRole("heading", { name: "Movement history" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Time / reason" })).toBeVisible();
});
