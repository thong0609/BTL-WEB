import { expect, test, type Route } from "@playwright/test";

// The revenue report (admin). Order is faked; the figures differ per tile so none passes by accident.
const P = "40000000-0000-4000-8000-000000000001";
const ok = (route: Route, json: unknown, status = 200) => route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });

function report(from: string, to: string, groupBy: "DAY" | "MONTH") {
  const series = groupBy === "DAY"
    ? [{ period: from, orderCount: 2, revenueAmount: "860000" }, { period: to, orderCount: 0, revenueAmount: "0" }]
    : [{ period: from.slice(0, 7), orderCount: 5, revenueAmount: "2150000" }];
  return {
    from, to, groupBy, timeZone: "Asia/Ho_Chi_Minh",
    totals: { orderCount: 3, revenueAmount: "1290000", subtotalAmount: "1240000", discountAmount: "40000", shippingFeeAmount: "90000", itemsSold: 7, averageOrderAmount: "430000" },
    series,
    topProducts: [{ productId: P, productName: "Bàn phím cơ K2", productSku: "KEY-K2-001", quantity: 7, revenueAmount: "1240000" }],
  };
}

test("RP1 the admin sees revenue, the columns with a tooltip, a table view and the best sellers; ranges ask again", async ({ page }) => {
  const asked: URLSearchParams[] = [];
  await page.route("**/api/v1/**", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/auth/refresh") return ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: "30000000-0000-4000-8000-000000000001", email: "staff@example.test", fullName: "Lan Admin", role: "ADMIN", status: "ACTIVE" } });
    if (url.pathname === "/api/v1/admin/reports/revenue") {
      asked.push(url.searchParams);
      const q = url.searchParams;
      return ok(route, report(q.get("from")!, q.get("to")!, q.get("groupBy") as "DAY" | "MONTH"));
    }
    if (url.pathname === "/api/v1/admin/orders/summary") return ok(route, { byStatus: {}, requiresAttention: 0, total: 0 });
    return ok(route, { code: "NOT_FOUND", message: "test", requestId: "ui-test" }, 404);
  });
  await page.goto("/admin/reports");
  await expect(page.getByRole("heading", { name: "Báo cáo doanh thu", level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("link", { name: "Báo cáo" })).toHaveAttribute("aria-current", "page");

  const totals = page.getByRole("region", { name: "Tổng kết" });
  await expect(totals.getByText("1.290.000 ₫")).toBeVisible();
  await expect(totals.getByText("Tiền hàng 1.240.000 ₫ − giảm giá 40.000 ₫ + phí giao 90.000 ₫")).toBeVisible();
  await expect(totals.getByText("430.000 ₫")).toBeVisible();
  await expect(totals.getByText("7", { exact: true })).toBeVisible();
  const first = asked[0];
  expect(first.get("groupBy")).toBe("DAY");
  expect((Date.parse(first.get("to")!) - Date.parse(first.get("from")!)) / 86_400_000).toBe(29);

  const chart = page.getByRole("region", { name: "Doanh thu theo ngày" });
  const column = chart.getByRole("listitem").first();
  await column.focus();
  await expect(chart.getByRole("tooltip")).toContainText("860.000 ₫");
  await expect(chart.getByRole("tooltip")).toContainText("2 đơn");
  await chart.getByText("Xem dạng bảng").click();
  await expect(chart.getByRole("table")).toContainText("860.000 ₫");

  const top = page.getByRole("region", { name: "Sản phẩm bán chạy" });
  await expect(top.getByRole("link", { name: "Bàn phím cơ K2" })).toHaveAttribute("href", `/products/${P}`);
  await expect(top).toContainText("1.240.000 ₫");

  await page.getByRole("button", { name: "12 tháng" }).click();
  await expect(page.getByRole("heading", { name: "Doanh thu theo tháng" })).toBeVisible();
  expect(asked.at(-1)?.get("groupBy")).toBe("MONTH");
  await expect(page.getByRole("button", { name: "12 tháng" })).toHaveAttribute("aria-pressed", "true");

  // A custom range the server would refuse is stopped here.
  const before = asked.length;
  await page.getByLabel("Từ ngày").fill("2026-12-10");
  await page.getByLabel("Đến ngày").fill("2026-12-01");
  await page.getByRole("button", { name: "Xem", exact: true }).click();
  await expect(page.getByText("Ngày bắt đầu phải trước ngày kết thúc.")).toBeVisible();
  expect(asked.length).toBe(before);
  await page.getByLabel("Đến ngày").fill("2026-12-12");
  await page.getByRole("combobox", { name: /^Theo/ }).selectOption("DAY");
  await page.getByRole("button", { name: "Xem", exact: true }).click();
  await expect.poll(() => asked.at(-1)?.toString()).toBe("from=2026-12-10&to=2026-12-12&groupBy=DAY");
});
