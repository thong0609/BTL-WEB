import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// Fake producers/auth exist only in this test harness. Production has no bypass.
const examples = JSON.parse(readFileSync(resolve(process.cwd(), "../../docs/order/fixtures/http.json"), "utf-8")).examples;
const quoted = examples.find((e: { name: string }) => e.name === "quote").responseBody;
const input = examples.find((e: { name: string }) => e.name === "create_cod").requestBody;
const accepted = examples.find((e: { name: string }) => e.name === "create_cod").responseBody;
const discounted = { ...quoted, discountAmount: "40000", couponCode: "SALE10", totalAmount: "390000" };
const userId = "10000000-0000-4000-8000-000000000001";

function ok(route: Route, json: unknown, status = 200) { return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } }); }
function failure(route: Route, code: string, status: number, details?: unknown) { return ok(route, { code, message: "test response", requestId: "ui-test-request", ...(details ? { details } : {}) }, status); }
type Seen = { method: string; path: string; body: unknown };

async function harness(page: Page, role: "CUSTOMER" | "ADMIN", handle: (route: Route, seen: Seen) => Promise<boolean>) {
  const seen: Seen[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/api/v1/auth/login" || path === "/api/v1/auth/refresh") {
      await ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: userId, email: "ui@example.test", fullName: "Người kiểm thử", role, status: "ACTIVE" } }); return;
    }
    const entry = { method: request.method(), path, body: request.postData() ? request.postDataJSON() : null };
    seen.push(entry);
    if (await handle(route, entry)) return;
    if (path.startsWith("/api/v1/admin/orders") || path.startsWith("/api/v1/admin/inventory")) { await failure(route, "NOT_FOUND", 404); return; }
    await failure(route, "NOT_FOUND", 404);
  });
  return seen;
}

async function checkout(page: Page) {
  await page.addInitScript((items) => sessionStorage.setItem("commerce.cart.v1", JSON.stringify(items)), quoted.items.map((i: { productId: string; quantity: number }) => ({ productId: i.productId, quantity: i.quantity })));
  await page.goto("/checkout");
  await expect(page.getByLabel("Mã giảm giá")).toBeVisible({ timeout: 20_000 });
}
const quotes = (seen: Seen[]) => seen.filter((s) => s.path === "/api/v1/orders/quote").map((s) => s.body as { couponCode?: string });

test("C1 a code takes money off the goods, goes into the order, and can be removed", async ({ page }) => {
  const seen = await harness(page, "CUSTOMER", async (route, call) => {
    if (call.path === "/api/v1/orders/quote") { await ok(route, (call.body as { couponCode?: string }).couponCode ? discounted : quoted); return true; }
    if (call.path === "/api/v1/orders") { await ok(route, accepted, 202); return true; }
    return false;
  });
  await checkout(page);
  await page.getByLabel("Mã giảm giá").fill("  sale10 ");
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Mã SALE10: giảm 40.000" })).toBeVisible();
  const summary = page.getByRole("region", { name: "Giỏ hàng và báo giá" });
  await expect(summary.getByText("Giảm giá (SALE10)")).toBeVisible();
  await expect(summary.getByText("−40.000 ₫")).toBeVisible();
  await expect(page.getByRole("button", { name: /Đặt hàng · 390\.000/ })).toBeVisible();
  expect(quotes(seen).at(-1)).toEqual({ items: [{ productId: quoted.items[0].productId, quantity: 2 }], couponCode: "SALE10" });

  // Removing the code asks for a plain quote again.
  await page.getByRole("button", { name: "Bỏ mã" }).click();
  await expect(page.getByRole("button", { name: /Đặt hàng · 430\.000/ })).toBeVisible();
  expect(quotes(seen).at(-1)?.couponCode).toBeUndefined();

  await page.getByLabel("Mã giảm giá").fill("SALE10");
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page.getByRole("button", { name: /Đặt hàng · 390\.000/ })).toBeVisible();
  await page.getByLabel("Họ tên người nhận").fill(input.recipient.name);
  await page.getByLabel("Số điện thoại").fill(input.recipient.phone);
  await page.getByLabel("Tỉnh/Thành phố").selectOption(input.recipient.provinceCode);
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption(input.recipient.wardCode);
  await page.getByLabel("Số nhà, tên đường").fill(input.recipient.streetAddress);
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`, { timeout: 20_000 });
  const order = seen.find((s) => s.path === "/api/v1/orders" && s.method === "POST")?.body as Record<string, unknown>;
  expect(order.couponCode).toBe("SALE10");
  expect(order.expectedDiscountAmount).toBe("40000");
});

test("C2 a refused code is explained and the quote stays as it was", async ({ page }) => {
  const seen = await harness(page, "CUSTOMER", async (route, call) => {
    if (call.path !== "/api/v1/orders/quote") return false;
    const code = (call.body as { couponCode?: string }).couponCode;
    if (code === "BIG") await failure(route, "COUPON_MIN_SUBTOTAL", 409, { minSubtotalAmount: "500000" });
    else if (code) await failure(route, "COUPON_INVALID", 409);
    else await ok(route, quoted);
    return true;
  });
  await checkout(page);
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(page.getByRole("button", { name: /Đặt hàng · 430\.000/ })).toBeVisible();

  await page.getByLabel("Mã giảm giá").fill("big");
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page.locator("#coupon-problem")).toContainText("Mã chỉ áp dụng cho đơn có tiền hàng từ 500.000");
  await expect(page.getByLabel("Mã giảm giá")).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByRole("button", { name: /Đặt hàng · 430\.000/ })).toBeVisible();

  await page.getByLabel("Mã giảm giá").fill("KHONGCO");
  await expect(page.locator("#coupon-problem")).toHaveCount(0); // typing clears the old reason
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page.locator("#coupon-problem")).toContainText("Mã không tồn tại hoặc chưa được kích hoạt.");

  // Not a possible code: said at once, nothing sent.
  const before = quotes(seen).length;
  await page.getByLabel("Mã giảm giá").fill("giảm 10");
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await expect(page.locator("#coupon-problem")).toContainText("Mã gồm 3–32 chữ cái không dấu");
  expect(quotes(seen)).toHaveLength(before);
});

test("C3 a code that runs out before the order is placed is dropped, with the reason", async ({ page }) => {
  await harness(page, "CUSTOMER", async (route, call) => {
    if (call.path === "/api/v1/orders/quote") { await ok(route, (call.body as { couponCode?: string }).couponCode ? discounted : quoted); return true; }
    if (call.path === "/api/v1/orders") { await failure(route, "COUPON_USED_UP", 409); return true; }
    return false;
  });
  await checkout(page);
  await page.getByLabel("Mã giảm giá").fill("SALE10");
  await page.getByRole("button", { name: "Áp dụng" }).click();
  await page.getByLabel("Họ tên người nhận").fill(input.recipient.name);
  await page.getByLabel("Số điện thoại").fill(input.recipient.phone);
  await page.getByLabel("Tỉnh/Thành phố").selectOption(input.recipient.provinceCode);
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption(input.recipient.wardCode);
  await page.getByLabel("Số nhà, tên đường").fill(input.recipient.streetAddress);
  await page.getByRole("button", { name: /Đặt hàng · 390\.000/ }).click();
  await expect(page.getByText("Mã đã hết lượt sử dụng.")).toBeVisible();
  await expect(page.getByText(/Mã giảm giá không còn dùng được nên tổng tiền đã thay đổi/)).toBeVisible();
  // The old total is gone until the customer checks the price again, now without the code.
  await expect(page.getByRole("button", { name: /Đặt hàng ·/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(page.getByRole("button", { name: /Đặt hàng · 430\.000/ })).toBeVisible();
});

const coupon = {
  id: "20000000-0000-4000-8000-000000000001", code: "SALE10", description: "Khai trương", percentOff: 10, amountOff: null, maxDiscountAmount: "50000", minSubtotalAmount: "300000",
  startsAt: "2026-12-01T00:00:00Z", endsAt: null, usageLimit: 100, perCustomerLimit: 1, isActive: true, usedCount: 3, version: 0, createdAt: "2026-12-01T00:00:00Z",
};

test("C4 an admin lists, creates and switches off codes", async ({ page }) => {
  let list: Record<string, unknown>[] = [coupon];
  const seen = await harness(page, "ADMIN", async (route, call) => {
    if (call.path === "/api/v1/admin/coupons" && call.method === "GET") { await ok(route, { items: list }); return true; }
    if (call.path === "/api/v1/admin/coupons" && call.method === "POST") {
      const body = call.body as Record<string, unknown>;
      if (body.code === "SALE10") { await failure(route, "CONFLICT", 409); return true; }
      const created = { ...coupon, id: "20000000-0000-4000-8000-000000000002", description: null, percentOff: null, maxDiscountAmount: null, minSubtotalAmount: "0", usageLimit: null, ...body, usedCount: 0, createdAt: "2026-12-15T00:00:00Z" };
      list = [created, ...list];
      await ok(route, created, 201); return true;
    }
    if (call.path === `/api/v1/admin/coupons/${coupon.id}` && call.method === "PATCH") {
      list = [{ ...coupon, isActive: false, version: 1 }];
      await ok(route, list[0]); return true;
    }
    return false;
  });
  await page.goto("/admin/coupons");
  await expect(page.getByRole("heading", { name: "Mã giảm giá", level: 1 })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("link", { name: "Mã giảm giá" })).toHaveAttribute("aria-current", "page");
  const row = page.getByRole("row").filter({ hasText: "SALE10" });
  await expect(row).toContainText("Giảm 10%, tối đa 50.000");
  await expect(row).toContainText("đơn từ 300.000");
  await expect(row).toContainText("3 / 100");
  await expect(row).toContainText("Đang dùng được");

  // Checked before sending.
  const create = page.getByRole("region", { name: "Tạo mã mới" });
  await create.getByLabel(/^Mã/).fill("x");
  await create.getByRole("button", { name: "Tạo mã" }).click();
  await expect(create.getByRole("alert")).toContainText("Mã cần 3–32 ký tự");
  await create.getByLabel(/^Mã/).fill("sale10");
  await create.getByLabel("Phần trăm giảm (1–100)").fill("10");
  await create.getByRole("button", { name: "Tạo mã" }).click();
  await expect(create.getByRole("alert")).toContainText("Mã này đã tồn tại");

  await create.getByLabel(/^Mã/).fill("freeship");
  await create.getByLabel("Số tiền cố định").check();
  await create.getByLabel("Số tiền giảm (₫)").fill("30.000");
  await create.getByLabel("Lượt mỗi khách").fill("");
  await create.getByRole("button", { name: "Tạo mã" }).click();
  await expect(create.getByRole("status")).toContainText("Đã tạo mã FREESHIP.");
  const posted = seen.filter((s) => s.method === "POST" && s.path === "/api/v1/admin/coupons").at(-1)?.body;
  expect(posted).toEqual({ code: "FREESHIP", amountOff: "30000", perCustomerLimit: null });
  await expect(page.getByRole("row").filter({ hasText: "FREESHIP" })).toContainText("Giảm 30.000");

  await row.getByRole("button", { name: "Tắt mã SALE10" }).click();
  await expect(page.getByText("Đã tắt mã SALE10.")).toBeVisible();
  const patch = seen.find((s) => s.method === "PATCH")?.body;
  expect(patch).toEqual({ isActive: false, expectedVersion: 0 });
  await expect(page.getByRole("row").filter({ hasText: "SALE10" }).first()).toContainText("Đã tắt");
});
