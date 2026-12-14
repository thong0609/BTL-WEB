import { expect, test, type Page, type Route } from "@playwright/test";

// The admin area's own frame. The API is faked: only the frame and its navigation are under test.

function ok(route: Route, json: unknown, status = 200) {
  return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });
}

async function signedIn(page: Page, role: "ADMIN" | "CUSTOMER") {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/auth/refresh") {
      await ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000001", email: "staff@example.test", fullName: "Lan Admin", role, status: "ACTIVE" } });
      return;
    }
    if (path === "/api/v1/auth/logout") { await route.fulfill({ status: 204 }); return; }
    if (path.startsWith("/api/v1/admin/") || path === "/api/v1/categories") {
      await ok(route, { items: [], page: 1, pageSize: 20, total: 0 });
      return;
    }
    await ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
  });
}

test("admin pages have a sidebar of sections and none of the store's search, cart or footer", async ({ page }) => {
  await signedIn(page, "ADMIN");
  await page.goto("/admin/categories");
  const sidebar = page.getByRole("navigation", { name: "Khu quản trị" });
  await expect(sidebar).toBeVisible();
  for (const name of ["Tổng quan", "Đơn hàng", "Sản phẩm", "Danh mục", "Tồn kho", "Hệ thống"]) {
    await expect(sidebar.getByRole("link", { name })).toBeVisible();
  }
  await expect(sidebar.getByRole("link", { name: "Danh mục" })).toHaveAttribute("aria-current", "page");
  await expect(sidebar.getByRole("link", { name: "Tổng quan" })).not.toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("banner")).toContainText("Lan Admin");
  await expect(page.getByRole("searchbox")).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Giỏ hàng/ })).toHaveCount(0);
  await expect(page.getByRole("contentinfo")).toHaveCount(0);

  await sidebar.getByRole("link", { name: "Hệ thống" }).click();
  await expect(page).toHaveURL("/admin/system");
  await expect(page.getByRole("heading", { name: "Hệ thống", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Kiểm tra kết nối" })).toBeVisible();
  await expect(sidebar.getByRole("link", { name: "Hệ thống" })).toHaveAttribute("aria-current", "page");

  await page.getByRole("link", { name: "Về cửa hàng" }).click();
  await expect(page).toHaveURL("/");
  // Back in the store, an admin gets one way back instead of the old strip of admin links.
  await expect(page.getByRole("navigation", { name: "Khu quản trị" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Quản trị", exact: true })).toHaveAttribute("href", "/admin");
});

test("on a phone the sidebar opens from the menu button and closes after choosing a section", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await signedIn(page, "ADMIN");
  await page.goto("/admin");
  const sidebar = page.getByRole("navigation", { name: "Khu quản trị" });
  const menu = page.getByRole("button", { name: "Mở menu quản trị" });
  await expect(sidebar).toBeHidden();
  await menu.click();
  await expect(sidebar).toBeVisible();
  await expect(page.getByRole("button", { name: "Đóng menu quản trị" })).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(sidebar).toBeHidden();
  await expect(menu).toBeFocused();
  await menu.click();
  await sidebar.getByRole("link", { name: "Đơn hàng" }).click();
  await expect(page).toHaveURL("/admin/orders");
  await expect(sidebar).toBeHidden();
});

test("a customer who opens an admin page sees no admin sections", async ({ page }) => {
  await signedIn(page, "CUSTOMER");
  await page.goto("/admin/orders");
  await expect(page.getByRole("alert").filter({ hasText: "quản trị viên" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Khu quản trị" })).toHaveCount(0);
});
