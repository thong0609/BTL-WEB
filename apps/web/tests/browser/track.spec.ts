import { expect, test, type Page, type Route } from "@playwright/test";
import { installApi, waitForHydration } from "./auth-harness";

// Order lookup without signing in (DEC-32). Order is faked; the page route answers before the auth harness.

const NUMBER = "3F2A0000000040008000000000000001";
const ORDER = {
  orderNumber: NUMBER, status: "SHIPPING", paymentMethod: "COD", paymentStatus: null, recipientName: "K. T. A",
  items: [{ name: "Chuột Logitech G102", quantity: 2, lineTotalAmount: "500000" }], subtotalAmount: "500000", shippingFeeAmount: "30000",
  discountAmount: "0", totalAmount: "530000", currency: "VND", createdAt: "2026-12-16T03:00:00Z",
  history: [{ toStatus: "PROCESSING", createdAt: "2026-12-16T03:00:00Z" }, { toStatus: "SHIPPING", createdAt: "2026-12-16T05:00:00Z" }],
};
const ok = (route: Route, json: unknown, status = 200) => route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });

async function lookup(page: Page) {
  const sent: unknown[] = [];
  await page.route("**/api/v1/order-lookup", async (route) => {
    const body = route.request().postDataJSON() as { orderNumber: string; phone: string };
    sent.push(body);
    if (sent.length > 3) return ok(route, { code: "RATE_LIMITED", message: "test", requestId: "ui-test", details: { retryAfterSeconds: 600 } }, 429);
    if (body.phone.replace(/\D/g, "") !== "0900000001") return ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
    return ok(route, ORDER);
  });
  return sent;
}

test("T1 a visitor finds an order by number and phone, and is stopped after many wrong tries", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: false });
  const sent = await lookup(page);
  await page.goto("/track");
  await waitForHydration(page, api);
  await expect(page.getByRole("heading", { level: 1, name: "Tra cứu đơn hàng" })).toBeVisible();
  const number = page.getByLabel("Mã đơn hàng");
  const phone = page.getByLabel("Số điện thoại nhận hàng");
  const go = page.getByRole("button", { name: "Tra cứu" });

  await go.click();
  await expect(page.locator("#track-problem")).toHaveText("Mã đơn chưa đúng: chỉ gồm chữ A–F và số.");
  expect(sent).toHaveLength(0);

  await number.fill(`#${NUMBER.toLowerCase()}`);
  await phone.fill("0911111111");
  await go.click();
  await expect(page.locator("#track-problem")).toHaveText("Không tìm thấy đơn với mã và số điện thoại này.");

  await phone.fill("0900 000 001");
  await go.click();
  const result = page.getByRole("region", { name: NUMBER });
  await expect(result).toBeVisible();
  await expect(result.getByText("Đang giao").first()).toBeVisible();
  await expect(result.getByText("Chuột Logitech G102")).toBeVisible();
  await expect(result.getByText(/530\.000/)).toBeVisible();
  expect(sent[1]).toEqual({ orderNumber: `#${NUMBER.toLowerCase()}`, phone: "0900 000 001" });

  await go.click();
  await go.click();
  await expect(page.locator("#track-problem")).toHaveText("Đã thử sai quá nhiều lần với mã đơn này. Thử lại sau khoảng 10 phút.");
  await expect(result).toHaveCount(0);
});

test("T2 the home page and footer lead to order tracking", async ({ page, context }) => {
  await installApi(context, { hasSession: false });
  await page.route("**/api/v1/**", (route) => route.fallback());
  await page.goto("/");
  await expect(page.getByRole("contentinfo").getByRole("link", { name: "Tra cứu đơn hàng" })).toHaveAttribute("href", "/track");
});
