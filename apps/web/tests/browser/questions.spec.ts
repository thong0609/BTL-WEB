import { expect, test, type Page, type Route } from "@playwright/test";
import { installApi, waitForHydration } from "./auth-harness";

// Product questions (DEC-31). Catalog and Order are faked; page routes answer before the auth harness.

const MOUSE = {
  id: "30000000-0000-4000-8000-000000000001", sku: "MS-G102", slug: "chuot-g102", name: "Chuột Logitech G102",
  categoryId: "10000000-0000-4000-8000-000000000001", description: "", specifications: {}, currency: "VND", status: "ACTIVE", version: 1,
  images: [], availability: "IN_STOCK", priceAmount: "250000", compareAtPriceAmount: null, saleEndsAt: null,
};
const answered = (n: number) => ({
  id: `61000000-0000-4000-8000-${String(n).padStart(12, "0")}`, authorName: `K. Khách ${n}`, question: `Câu hỏi số ${n}?`,
  answer: `Trả lời số ${n}.`, createdAt: "2026-12-01T03:00:00Z", answeredAt: "2026-12-02T03:00:00Z",
});
const ALL = Array.from({ length: 7 }, (_, i) => answered(i + 1));
const ok = (route: Route, json: unknown, status = 200) => route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });

async function shop(page: Page, limitAfter = 99) {
  const asked: unknown[] = [];
  const mine: { items: unknown[]; canAsk: boolean } = { items: [], canAsk: true };
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path === `/api/v1/products/${MOUSE.id}` || path === `/api/v1/products/by-slug/${MOUSE.slug}`) return ok(route, MOUSE);
    if (path === "/api/v1/categories") return ok(route, { items: [], page: 1, pageSize: 50, total: 0 });
    if (path === "/api/v1/reviews/summary") return ok(route, { items: [] });
    if (path === `/api/v1/products/${MOUSE.id}/reviews`) return ok(route, { summary: { productId: MOUSE.id, count: 0, average: null, distribution: [0, 0, 0, 0, 0] }, items: [], page: 1, pageSize: 10, total: 0 });
    if (path === `/api/v1/products/${MOUSE.id}/questions`) {
      const n = Number(url.searchParams.get("page"));
      const size = Number(url.searchParams.get("pageSize"));
      return ok(route, { items: ALL.slice((n - 1) * size, n * size), page: n, pageSize: size, total: ALL.length });
    }
    if (path === `/api/v1/products/${MOUSE.id}/questions/mine`) {
      if (request.method() === "POST") {
        const body = request.postDataJSON() as { question: string };
        asked.push(body);
        if (asked.length > limitAfter) return ok(route, { code: "QUESTION_LIMIT", message: "test", requestId: "ui-test" }, 409);
        const row = { id: `62000000-0000-4000-8000-00000000000${asked.length}`, authorName: "K. K. Thử", question: body.question, answer: null, createdAt: "2026-12-16T03:00:00Z", answeredAt: null, isHidden: false };
        mine.items.unshift(row);
        return ok(route, row, 201);
      }
      return ok(route, mine);
    }
    if (path.endsWith("/related") || path.endsWith("/bought-together")) return ok(route, { items: [], days: 180, productIds: [] });
    return route.fallback();
  });
  return asked;
}

test("Q1 answered questions show to everyone, more load, and a visitor is asked to sign in", async ({ page, context }) => {
  await installApi(context, { hasSession: false });
  await shop(page);
  await page.goto(`/products/${MOUSE.slug}`);
  const box = page.getByRole("region", { name: "Hỏi đáp" });
  await expect(box.getByText("Câu hỏi số 1?")).toBeVisible({ timeout: 30_000 });
  await expect(box.getByText("Trả lời số 1.")).toBeVisible();
  await expect(box.getByText(/^Câu hỏi số \d\?$/)).toHaveCount(5);
  await box.getByRole("button", { name: "Xem thêm câu hỏi" }).click();
  await expect(box.getByText(/^Câu hỏi số \d\?$/)).toHaveCount(7);
  await expect(box.getByRole("button", { name: "Xem thêm câu hỏi" })).toHaveCount(0);
  await expect(box.getByRole("link", { name: "Đăng nhập" })).toBeVisible();
});

test("Q2 a customer asks, sees it waiting, and is told when too many wait", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const asked = await shop(page, 1);
  await page.goto(`/products/${MOUSE.slug}`);
  await waitForHydration(page, api);
  const box = page.getByRole("region", { name: "Hỏi đáp" });
  const field = box.getByLabel("Câu hỏi của bạn", { exact: true });
  await expect(field).toBeVisible({ timeout: 30_000 });
  await box.getByRole("button", { name: "Gửi câu hỏi" }).click();
  await expect(box.getByText("Hãy nhập câu hỏi.")).toBeVisible();
  expect(asked).toHaveLength(0);

  await field.fill("  Có dùng được với Mac không?  ");
  await box.getByRole("button", { name: "Gửi câu hỏi" }).click();
  await expect(box.getByText("Đã gửi. Cửa hàng sẽ trả lời sớm.")).toBeVisible();
  expect(asked[0]).toEqual({ question: "Có dùng được với Mac không?" });
  await expect(field).toHaveValue("");
  await expect(box.getByText("Có dùng được với Mac không?")).toBeVisible();
  await expect(box.getByText(/đang chờ trả lời/)).toBeVisible();

  await field.fill("Câu nữa");
  await box.getByRole("button", { name: "Gửi câu hỏi" }).click();
  await expect(box.getByRole("alert")).toHaveText("Bạn đã có 3 câu hỏi đang chờ trả lời cho sản phẩm này.");
});

test("Q3 the admin answers a waiting question and hides one", async ({ page }) => {
  const writes: { method: string; path: string; body: unknown }[] = [];
  const queries: URLSearchParams[] = [];
  const row = { ...answered(1), answer: null, answeredAt: null, productId: MOUSE.id, productName: MOUSE.name, customerId: "10000000-0000-4000-8000-000000000001", isHidden: false };
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path === "/api/v1/auth/refresh") return ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000009", email: "staff@example.test", fullName: "Lan Admin", role: "ADMIN", status: "ACTIVE" } });
    if (path === "/api/v1/admin/questions") { queries.push(url.searchParams); return ok(route, { items: [row], page: 1, pageSize: 20, total: 1 }); }
    if (path.startsWith(`/api/v1/admin/questions/${row.id}`)) {
      const body = request.postDataJSON() as { answer?: string; isHidden?: boolean };
      writes.push({ method: request.method(), path, body });
      if (body.answer !== undefined) { row.answer = body.answer as never; row.answeredAt = "2026-12-16T04:00:00Z" as never; }
      if (body.isHidden !== undefined) row.isHidden = body.isHidden;
      return ok(route, row);
    }
    if (path.startsWith("/api/v1/admin/orders/summary")) return ok(route, { byStatus: {}, requiresAttention: 0, total: 0 });
    return ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
  });
  await page.goto("/admin/questions");
  await expect(page.getByRole("heading", { name: "Hỏi đáp sản phẩm", level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => queries[0]?.get("state")).toBe("PENDING");
  const item = page.locator(`[data-question-id="${row.id}"]`);
  await expect(item.getByText("Câu hỏi số 1?")).toBeVisible();
  await item.getByRole("button", { name: "Lưu câu trả lời" }).click();
  await expect(item.getByText("Hãy nhập câu trả lời.")).toBeVisible();
  await item.getByLabel("Trả lời").fill(" Có, qua Bluetooth. ");
  await item.getByRole("button", { name: "Lưu câu trả lời" }).click();
  await expect(page.getByText("Đã lưu câu trả lời.")).toBeVisible();
  expect(writes[0]).toEqual({ method: "PUT", path: `/api/v1/admin/questions/${row.id}/answer`, body: { answer: "Có, qua Bluetooth." } });

  await item.getByRole("button", { name: "Ẩn" }).click();
  await expect(page.getByText("Đã ẩn câu hỏi.")).toBeVisible();
  expect(writes[1]).toEqual({ method: "PATCH", path: `/api/v1/admin/questions/${row.id}`, body: { isHidden: true } });

  await page.getByLabel("Lọc").selectOption("all");
  await expect.poll(() => queries.at(-1)?.has("state")).toBe(false);
  await expect(page.getByRole("link", { name: "Hỏi đáp" })).toHaveAttribute("href", "/admin/questions");
});
