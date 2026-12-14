import { expect, test, type Page, type Route } from "@playwright/test";

// The admin overview and the sidebar counts. The API is faked with figures that differ per
// card, so a card showing the wrong figure cannot pass by accident.

const KEYBOARD = "40000000-0000-4000-8000-000000000001";
const MOUSE = "40000000-0000-4000-8000-000000000002";
const BY_STATUS = { PROCESSING: 1, AWAITING_CONFIRMATION: 3, PREPARING: 2, SHIPPING: 4, COMPLETED: 7, CANCELLING: 0, CANCELLED: 1, REJECTED: 0 };
const ORDER = { id: "50000000-0000-4000-8000-000000000001", orderNumber: "ORD-20261214-0001", status: "AWAITING_CONFIRMATION", paymentStatus: "AWAITING_COLLECTION", totalAmount: "1250000", currency: "VND", createdAt: "2026-12-14T03:00:00Z" };

function ok(route: Route, json: unknown, status = 200) {
  return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });
}

const stock = (productId: string, onHand: number, threshold: number) => ({ productId, onHandQuantity: onHand, reservedQuantity: 0, availableQuantity: onHand, lowStockThreshold: threshold, version: 1 });

async function admin(page: Page, { ordersDown = false } = {}) {
  const orderQueries: URLSearchParams[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    if (path === "/api/v1/auth/refresh") {
      await ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000001", email: "staff@example.test", fullName: "Lan Admin", role: "ADMIN", status: "ACTIVE" } });
    } else if (path.startsWith("/api/v1/admin/orders") && ordersDown) {
      await ok(route, { code: "SERVICE_UNAVAILABLE", message: "test", requestId: "ui-test" }, 503);
    } else if (path === "/api/v1/admin/orders/summary") {
      await ok(route, { byStatus: BY_STATUS, requiresAttention: 5, total: 18 });
    } else if (path === "/api/v1/admin/orders") {
      orderQueries.push(url.searchParams);
      await ok(route, { items: [ORDER], page: 1, pageSize: Number(url.searchParams.get("pageSize")), total: 1 });
    } else if (path === "/api/v1/admin/inventory") {
      const low = url.searchParams.get("lowStock") === "true";
      const items = low ? [stock(KEYBOARD, 0, 5), stock(MOUSE, 2, 5)] : [];
      await ok(route, { items: items.slice(0, Number(url.searchParams.get("pageSize"))), page: 1, pageSize: Number(url.searchParams.get("pageSize")), total: items.length });
    } else if (path === `/api/v1/admin/products/${KEYBOARD}`) {
      await ok(route, { id: KEYBOARD, sku: "KEY-K2-001", name: "Bàn phím cơ K2" });
    } else {
      // The mouse's product cannot be read: its row must still show, under its id.
      await ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
    }
  });
  return orderQueries;
}

test("the overview counts the work waiting and the sidebar shows the same counts", async ({ page }) => {
  await admin(page);
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Tổng quan", level: 1 })).toBeVisible();
  const todo = page.getByRole("region", { name: "Việc cần làm" });
  for (const [title, value] of [["Chờ xác nhận", "3"], ["Cần xử lý", "5"], ["Chuẩn bị hàng", "2"], ["Đang giao", "4"], ["Sắp hết hàng", "2"]]) {
    await expect(todo.getByRole("link", { name: new RegExp(`^${title}\\s*${value}\\b`) })).toBeVisible();
  }
  const statuses = page.getByRole("region", { name: "Đơn theo trạng thái" });
  await expect(statuses).toContainText("Tổng 18 đơn");
  await expect(statuses.getByRole("link", { name: /Hoàn thành\s*7/ })).toHaveAttribute("href", "/admin/orders?status=COMPLETED");

  const recent = page.getByRole("region", { name: "Đơn mới nhất" });
  await expect(recent.getByRole("link", { name: ORDER.orderNumber })).toHaveAttribute("href", `/admin/orders/${ORDER.id}`);
  const low = page.getByRole("region", { name: "Hàng sắp hết" });
  await expect(low).toContainText("Bàn phím cơ K2");
  await expect(low).toContainText("KEY-K2-001");
  await expect(low).toContainText(`Sản phẩm ${MOUSE.slice(0, 8)}`);
  await expect(low).toContainText("Còn 2 · ngưỡng 5");

  const sidebar = page.getByRole("navigation", { name: "Khu quản trị" });
  await expect(sidebar.getByRole("link", { name: /^Đơn hàng\s*,\s*3 đơn chờ xác nhận$/ })).toBeVisible();
  await expect(sidebar.getByRole("link", { name: /^Tồn kho\s*,\s*2 mặt hàng sắp hết$/ })).toBeVisible();
});

test("each card opens the list it counts, already filtered", async ({ page }) => {
  const orderQueries = await admin(page);
  await page.goto("/admin");
  const todo = page.getByRole("region", { name: "Việc cần làm" });

  await todo.getByRole("link", { name: /^Chờ xác nhận/ }).click();
  await expect(page).toHaveURL("/admin/orders?status=AWAITING_CONFIRMATION");
  await expect(page.getByLabel("Trạng thái")).toHaveValue("AWAITING_CONFIRMATION");
  await expect.poll(() => orderQueries.at(-1)?.get("status")).toBe("AWAITING_CONFIRMATION");

  await page.goto("/admin");
  await todo.getByRole("link", { name: /^Cần xử lý/ }).click();
  await expect(page).toHaveURL("/admin/orders?attention=1");
  const attention = page.getByRole("checkbox", { name: "Chỉ đơn cần xử lý" });
  await expect(attention).toBeChecked();
  await expect.poll(() => orderQueries.at(-1)?.get("attention")).toBe("true");
  await attention.uncheck();
  await expect.poll(() => orderQueries.at(-1)?.has("attention")).toBe(false);

  await page.goto("/admin");
  await todo.getByRole("link", { name: /^Sắp hết hàng/ }).click();
  await expect(page).toHaveURL("/admin/inventory?filter=low");
  await expect(page.getByRole("button", { name: "Cần bổ sung" })).toHaveAttribute("aria-pressed", "true");
});

test("when the order service is down the stock figures still show", async ({ page }) => {
  await admin(page, { ordersDown: true });
  await page.goto("/admin");
  await expect(page.getByRole("alert").filter({ hasText: "Không tải được số liệu đơn hàng." })).toBeVisible();
  const todo = page.getByRole("region", { name: "Việc cần làm" });
  await expect(todo.getByRole("link", { name: /^Chờ xác nhận\s*—/ })).toBeVisible();
  await expect(todo.getByRole("link", { name: /^Sắp hết hàng\s*2\b/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Hàng sắp hết" })).toContainText("Bàn phím cơ K2");
  await expect(page.getByRole("region", { name: "Đơn theo trạng thái" })).toHaveCount(0);
});
