import { expect, test, type Page, type Route } from "@playwright/test";
import { installApi, waitForHydration } from "./auth-harness";

// Product reviews (DEC-25). Catalog and Order are faked; page routes answer before the auth harness.

const MOUSE = {
  id: "30000000-0000-4000-8000-000000000001", sku: "MS-G102", slug: "chuot-g102", name: "Chuột Logitech G102",
  categoryId: "10000000-0000-4000-8000-000000000001", description: "", specifications: {}, currency: "VND", status: "ACTIVE", version: 1,
  images: [], availability: "IN_STOCK", priceAmount: "250000", compareAtPriceAmount: null, saleEndsAt: null,
};
const SUMMARY = { productId: MOUSE.id, count: 12, average: "4.5", distribution: [0, 1, 0, 3, 8] };
const review = (n: number) => ({
  id: `60000000-0000-4000-8000-${String(n).padStart(12, "0")}`, authorName: `K. Khách ${n}`, rating: n % 2 ? 5 : 4,
  comment: `Nhận xét số ${n}`, createdAt: "2026-12-01T03:00:00Z", updatedAt: "2026-12-01T03:00:00Z",
});
const ALL = Array.from({ length: 12 }, (_, i) => review(i + 1));

/** Clicks the star itself, as a person does; the radio behind it is visually hidden. */
async function pick(page: Page, n: number) {
  const radio = page.getByRole("radio", { name: `${n} sao`, exact: true });
  await page.locator("label").filter({ has: radio }).click();
  await expect(radio).toBeChecked();
}

const ok = (route: Route, json: unknown, status = 200) => route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });

async function shop(page: Page, mine: { canReview: boolean; review: unknown; hidden?: boolean } | null = null) {
  const writes: { method: string; body: unknown }[] = [];
  let own = mine;
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path === "/api/v1/products") return ok(route, { items: [MOUSE], page: 1, pageSize: 16, total: 1 });
    if (path === `/api/v1/products/${MOUSE.id}` || path === `/api/v1/products/by-slug/${MOUSE.slug}`) return ok(route, MOUSE);
    if (path === "/api/v1/categories") return ok(route, { items: [], page: 1, pageSize: 50, total: 0 });
    if (path === "/api/v1/reviews/summary") return ok(route, { items: url.searchParams.getAll("productId").includes(MOUSE.id) ? [SUMMARY] : [] });
    if (path === `/api/v1/products/${MOUSE.id}/reviews`) {
      const page = Number(url.searchParams.get("page"));
      return ok(route, { summary: SUMMARY, items: ALL.slice((page - 1) * 10, page * 10), page, pageSize: 10, total: ALL.length });
    }
    if (path === `/api/v1/products/${MOUSE.id}/reviews/mine` && own) {
      const method = request.method();
      if (method === "PUT") {
        const body = request.postDataJSON() as { rating: number; comment: string | null };
        writes.push({ method, body });
        own = { canReview: true, review: { ...review(99), authorName: "K. K. Thử", rating: body.rating, comment: body.comment }, hidden: false };
      } else if (method === "DELETE") {
        writes.push({ method, body: null });
        own = { canReview: true, review: null, hidden: false };
        return route.fulfill({ status: 204, headers: { "Cache-Control": "no-store" } });
      }
      return ok(route, own);
    }
    return route.fallback();
  });
  return writes;
}

test("R1 cards and the product page show the rating; more reviews load; a visitor is asked to sign in", async ({ page }) => {
  await shop(page);
  await page.route("**/api/v1/auth/refresh", (route) => ok(route, { code: "AUTH_INVALID", message: "test", requestId: "ui-test" }, 401));
  await page.goto("/products");
  const card = page.getByRole("link").filter({ has: page.getByRole("heading", { name: MOUSE.name }) });
  await expect(card.getByText("4,5 trên 5 sao, 12 đánh giá")).toBeAttached({ timeout: 30_000 });
  await expect(card.getByText("4,5 (12)")).toBeVisible();

  await page.goto(`/products/${MOUSE.id}`);
  const reviews = page.getByRole("region", { name: "Đánh giá của khách hàng" });
  await expect(reviews.getByText("12 đánh giá")).toBeVisible({ timeout: 30_000 });
  await expect(reviews.getByText("Nhận xét số 10")).toBeVisible();
  await expect(reviews.getByText("Nhận xét số 11")).toHaveCount(0);
  await reviews.getByRole("button", { name: "Xem thêm đánh giá" }).click();
  await expect(reviews.getByText("Nhận xét số 12")).toBeVisible();
  await expect(reviews.getByRole("button", { name: "Xem thêm đánh giá" })).toHaveCount(0);
  await expect(reviews.getByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", /\/login\?/);
});

test("R2 a customer who received the product writes, edits and removes a review", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const writes = await shop(page, { canReview: true, review: null });
  await page.goto(`/products/${MOUSE.id}`);
  await waitForHydration(page, api);
  const reviews = page.getByRole("region", { name: "Đánh giá của khách hàng" });
  await expect(reviews.getByRole("heading", { name: "Viết đánh giá" })).toBeVisible({ timeout: 30_000 });
  await reviews.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(reviews.getByText("Chọn từ 1 đến 5 sao.")).toBeVisible();
  expect(writes).toHaveLength(0);

  await pick(page, 4);
  await reviews.getByLabel("Nhận xét (không bắt buộc)").fill("  Bấm êm, nhẹ tay.  ");
  await reviews.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(reviews.getByText("Đã lưu đánh giá. Cảm ơn bạn!")).toBeVisible();
  expect(writes[0]).toEqual({ method: "PUT", body: { rating: 4, comment: "Bấm êm, nhẹ tay." } });
  await expect(reviews.getByRole("heading", { name: "Đánh giá của bạn" })).toBeVisible();

  await reviews.getByRole("button", { name: "Sửa đánh giá" }).click();
  await pick(page, 5);
  await reviews.getByLabel("Nhận xét (không bắt buộc)").fill("   ");
  await reviews.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(reviews.getByText("Đã lưu đánh giá. Cảm ơn bạn!")).toBeVisible();
  expect(writes[1]).toEqual({ method: "PUT", body: { rating: 5, comment: null } });

  await reviews.getByRole("button", { name: "Xóa đánh giá" }).click();
  await reviews.getByRole("button", { name: "Xóa", exact: true }).click();
  await expect(reviews.getByText("Đã xóa đánh giá.")).toBeVisible();
  expect(writes[2].method).toBe("DELETE");
  await expect(reviews.getByRole("heading", { name: "Viết đánh giá" })).toBeVisible();
});

test("R3 a customer who has not received the product cannot write one; a hidden review says so", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  await shop(page, { canReview: false, review: null });
  await page.goto(`/products/${MOUSE.id}`);
  await waitForHydration(page, api);
  const reviews = page.getByRole("region", { name: "Đánh giá của khách hàng" });
  await expect(reviews.getByText("Bạn có thể đánh giá sau khi nhận được sản phẩm này.")).toBeVisible({ timeout: 30_000 });
  await expect(reviews.getByRole("button", { name: "Gửi đánh giá" })).toHaveCount(0);

  await page.unrouteAll({ behavior: "ignoreErrors" });
  await shop(page, { canReview: true, review: { ...review(99), comment: "Spam" }, hidden: true });
  await page.reload();
  await expect(reviews.getByText("Đánh giá này đã bị quản trị viên ẩn nên khách khác không thấy.")).toBeVisible({ timeout: 30_000 });
});

test("R4 the admin hides a review and filters by state", async ({ page }) => {
  const patches: unknown[] = [];
  const queries: URLSearchParams[] = [];
  const row = { ...review(1), productId: MOUSE.id, productName: MOUSE.name, customerId: "10000000-0000-4000-8000-000000000001", isHidden: false };
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path === "/api/v1/auth/refresh") return ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000009", email: "staff@example.test", fullName: "Lan Admin", role: "ADMIN", status: "ACTIVE" } });
    if (path === "/api/v1/admin/reviews") { queries.push(url.searchParams); return ok(route, { items: [row], page: 1, pageSize: 20, total: 1 }); }
    if (path === `/api/v1/admin/reviews/${row.id}` && request.method() === "PATCH") {
      const body = request.postDataJSON() as { isHidden: boolean };
      patches.push(body);
      row.isHidden = body.isHidden;
      return ok(route, row);
    }
    if (path.startsWith("/api/v1/admin/orders/summary")) return ok(route, { byStatus: {}, requiresAttention: 0, total: 0 });
    return ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
  });
  await page.goto("/admin/reviews");
  await expect(page.getByRole("heading", { name: "Đánh giá sản phẩm", level: 1 })).toBeVisible({ timeout: 30_000 });
  const line = page.getByRole("row").filter({ hasText: "Nhận xét số 1" });
  await expect(line.getByText("Đang hiện")).toBeVisible();
  await expect(line.getByRole("link", { name: MOUSE.name })).toHaveAttribute("href", `/products/${MOUSE.id}`);
  await line.getByRole("button", { name: "Ẩn" }).click();
  await expect(page.getByText("Đã ẩn đánh giá.")).toBeVisible();
  expect(patches).toEqual([{ isHidden: true }]);
  await expect(line.getByRole("button", { name: "Hiện lại" })).toBeVisible();

  await page.getByLabel("Lọc").selectOption("hidden");
  await expect.poll(() => queries.at(-1)?.get("hidden")).toBe("true");
  expect(queries[0].get("hidden")).toBeNull();
});
