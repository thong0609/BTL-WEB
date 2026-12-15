import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { installApi, waitForHydration } from "./auth-harness";

// Test-only stub of Order's quote with fees by zone (DEC-24): the shop is in 79 (South).
const examples = JSON.parse(readFileSync(resolve(process.cwd(), "../../docs/order/fixtures/http.json"), "utf-8")).examples;
const quoted = examples.find((e: { name: string }) => e.name === "quote").responseBody;
const FEES: Record<string, [string, string]> = { "79": ["SAME_PROVINCE", "20000"], "92": ["SAME_REGION", "30000"], "01": ["OTHER_REGION", "40000"] };

async function shop(page: Page) {
  const quotes: { provinceCode?: string }[] = [];
  await page.addInitScript((items) => sessionStorage.setItem("commerce.cart.v1", JSON.stringify(items)), quoted.items.map((i: { productId: string; quantity: number }) => ({ productId: i.productId, quantity: i.quantity })));
  await page.route("**/api/v1/orders/quote", async (route) => {
    const body = route.request().postDataJSON() as { provinceCode?: string };
    quotes.push(body);
    const [zone, fee] = body.provinceCode ? FEES[body.provinceCode] : [null, "40000"];
    const total = String(Number(quoted.subtotalAmount) + Number(fee));
    await route.fulfill({ status: 200, json: { ...quoted, shippingFeeAmount: fee, totalAmount: total, shippingZone: zone, freeShippingMinSubtotalAmount: "1000000" } });
  });
  return quotes;
}

test("S1 the fee follows the province: an estimate first, then the zone's fee, asked again on change", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const quotes = await shop(page);
  await page.goto("/checkout");
  await waitForHydration(page, api);
  const cart = page.getByRole("region", { name: "Giỏ hàng và báo giá" });
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(cart.getByText("Phí giao hàng (tạm tính)")).toBeVisible();
  await expect(cart.getByText(/Chọn tỉnh\/thành để xem phí đúng/)).toBeVisible();
  await expect(cart.getByText("Mua thêm 600.000 ₫ để được miễn phí giao hàng.")).toBeVisible();
  expect(quotes.at(-1)?.provinceCode).toBeUndefined();

  // Choosing a province asks Order again, for that province.
  await page.getByLabel("Tỉnh/Thành phố").selectOption("79");
  await expect(cart.getByText("Phí giao hàng (nội tỉnh)")).toBeVisible();
  await expect(cart.getByText("420.000 ₫", { exact: true })).toBeVisible();
  expect(quotes.at(-1)?.provinceCode).toBe("79");
  await page.getByLabel("Tỉnh/Thành phố").selectOption("01");
  await expect(cart.getByText("Phí giao hàng (khác miền)")).toBeVisible();
  await expect(page.getByRole("button", { name: "Đặt hàng · 440.000 ₫" })).toBeVisible();
  expect(quotes.map((q) => q.provinceCode ?? null)).toEqual([null, "79", "01"]);
});

test("S2 a free-shipping order says so", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  await page.addInitScript((items) => sessionStorage.setItem("commerce.cart.v1", JSON.stringify(items)), quoted.items.map((i: { productId: string; quantity: number }) => ({ productId: i.productId, quantity: i.quantity })));
  await page.route("**/api/v1/orders/quote", (route) => route.fulfill({ status: 200, json: { ...quoted, shippingFeeAmount: "0", totalAmount: quoted.subtotalAmount, shippingZone: "SAME_PROVINCE", freeShippingMinSubtotalAmount: "400000" } }));
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  const cart = page.getByRole("region", { name: "Giỏ hàng và báo giá" });
  await expect(cart.getByText("Miễn phí", { exact: true })).toBeVisible();
  await expect(cart.getByText("Đơn của bạn được miễn phí giao hàng.")).toBeVisible();
});
