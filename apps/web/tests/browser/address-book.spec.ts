import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { installApi, token, USER, waitForHydration } from "./auth-harness";

// Test-only stubs: a fake Identity address book with the same rules (10 at most, one default).
// The unit list is the real file the web serves at /data/vn-divisions.json.
const examples = JSON.parse(readFileSync(resolve(process.cwd(), "../../docs/order/fixtures/http.json"), "utf-8")).examples;
const quoted = examples.find((e: { name: string }) => e.name === "quote").responseBody;
const accepted = examples.find((e: { name: string }) => e.name === "create_cod").responseBody;
const PLACES: Record<string, [string, string]> = { "79:26743": ["Thành phố Hồ Chí Minh", "Phường Bến Thành"], "01:00166": ["Thành phố Hà Nội", "Phường Cầu Giấy"] };
type Row = Record<string, unknown> & { id: string; isDefault: boolean };
type Sent = { method: string; path: string; body: unknown };

function row(fields: Record<string, unknown>, isDefault: boolean): Row {
  const place = PLACES[`${fields.provinceCode}:${fields.wardCode}`];
  const now = new Date().toISOString();
  return {
    id: randomUUID(), label: null, ...fields, isDefault,
    provinceName: place?.[0] ?? null, wardName: place?.[1] ?? null,
    fullAddress: place ? `${fields.streetAddress}, ${place[1]}, ${place[0]}` : null, current: !!place, createdAt: now, updatedAt: now,
  };
}
const home = { label: "Nhà", recipientName: "Khách kiểm thử", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi" };

async function book(page: Page, start: Row[] = []) {
  const rows = [...start];
  const sent: Sent[] = [];
  const view = () => [...rows].sort((a, b) => Number(b.isDefault) - Number(a.isDefault));
  await page.route("**/api/v1/users/me/addresses**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api\/v1/, "");
    const body = request.postData() ? request.postDataJSON() : null;
    sent.push({ method: request.method(), path, body });
    const json = (status: number, value?: unknown) => route.fulfill({ status, json: value ?? {}, headers: { "Cache-Control": "no-store" } });
    if (request.method() === "GET") return json(200, { items: view(), limit: 10 });
    if (request.method() === "POST") {
      if (rows.length >= 10) return json(409, { code: "ADDRESS_LIMIT_REACHED", message: "test", requestId: "ui-test", details: { limit: 10 } });
      const first = rows.length === 0, isDefault = first || body.isDefault === true;
      if (isDefault) rows.forEach((r) => { r.isDefault = false; });
      const fields = { ...body };
      delete fields.isDefault;
      const created = row(fields, isDefault);
      rows.push(created);
      return json(201, created);
    }
    const id = path.split("/").pop();
    const found = rows.find((r) => r.id === id);
    if (!found) return json(404, { code: "NOT_FOUND", message: "test", requestId: "ui-test" });
    if (request.method() === "DELETE") {
      rows.splice(rows.indexOf(found), 1);
      if (found.isDefault && rows.length) rows[0].isDefault = true;
      return route.fulfill({ status: 204, headers: { "Cache-Control": "no-store" } });
    }
    if (body.isDefault === true) rows.forEach((r) => { r.isDefault = false; });
    const { isDefault, ...fields } = body;
    Object.assign(found, row({ ...found, ...fields }, isDefault === true || found.isDefault), { id: found.id, createdAt: found.createdAt });
    return json(200, found);
  });
  return { rows, sent };
}
const section = (page: Page) => page.locator("section[aria-labelledby='address-book-title']");

test("AB1 a customer adds, edits, makes default and deletes addresses; ward search ignores accents", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const { rows, sent } = await book(page);
  await page.goto("/account");
  await waitForHydration(page, api);
  const box = section(page);
  await expect(box.getByText("Chưa có địa chỉ nào.")).toBeVisible();
  await box.getByRole("button", { name: "Thêm địa chỉ" }).click();
  await box.getByLabel("Tên gợi nhớ (không bắt buộc)").fill("Nhà");
  await box.getByLabel("Họ tên người nhận").fill("Khách kiểm thử");
  await box.getByLabel("Số điện thoại").fill("090 000 0001");
  // Nothing chosen yet: the page marks the fields and sends nothing.
  await box.getByRole("button", { name: "Lưu địa chỉ" }).click();
  await expect(box.getByText("Chọn tỉnh/thành phố.")).toBeVisible();
  expect(sent.filter((s) => s.method === "POST")).toHaveLength(0);
  await box.getByLabel("Tỉnh/Thành phố").selectOption({ label: "Thành phố Hồ Chí Minh" });
  await box.getByLabel("Tìm phường/xã").fill("BEN THANH");
  await expect(box.getByLabel("Phường/Xã", { exact: true }).locator("option")).toHaveText(["Chọn phường/xã (1)", "Phường Bến Thành"]);
  await box.getByLabel("Phường/Xã", { exact: true }).selectOption("26743");
  await box.getByLabel("Số nhà, tên đường").fill(" 12 Nguyễn Trãi ");
  await box.getByRole("button", { name: "Lưu địa chỉ" }).click();
  await expect(box.getByRole("status")).toHaveText("Đã thêm địa chỉ.");
  expect(sent.find((s) => s.method === "POST")?.body).toEqual({ label: "Nhà", recipientName: "Khách kiểm thử", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi" });
  await expect(box.getByText("12 Nguyễn Trãi, Phường Bến Thành, Thành phố Hồ Chí Minh")).toBeVisible();
  await expect(box.getByText("Mặc định", { exact: true })).toBeVisible();
  await expect(box.getByText("1/10 địa chỉ")).toBeVisible();

  // A second address, then make it the default.
  await box.getByRole("button", { name: "Thêm địa chỉ" }).click();
  await box.getByLabel("Họ tên người nhận").fill("Đồng nghiệp");
  await box.getByLabel("Số điện thoại").fill("0900000002");
  await box.getByLabel("Tỉnh/Thành phố").selectOption("01");
  await box.getByLabel("Phường/Xã", { exact: true }).selectOption("00166");
  await box.getByLabel("Số nhà, tên đường").fill("45 Cầu Giấy");
  await box.getByRole("button", { name: "Lưu địa chỉ" }).click();
  await expect(box.getByText("2/10 địa chỉ")).toBeVisible();
  await box.getByRole("button", { name: "Đặt làm mặc định" }).click();
  await expect(box.locator("li").first()).toContainText("45 Cầu Giấy");
  expect(sent.at(-2)?.body).toEqual({ isDefault: true });
  expect(rows.filter((r) => r.isDefault).map((r) => r.streetAddress)).toEqual(["45 Cầu Giấy"]);

  // Edit sends the province and ward together, and never isDefault: false.
  await box.getByRole("button", { name: "Sửa: Nhà" }).click();
  await box.getByLabel("Số nhà, tên đường").fill("14 Nguyễn Trãi");
  await box.getByRole("button", { name: "Lưu địa chỉ" }).click();
  await expect(box.getByRole("status")).toHaveText("Đã lưu thay đổi.");
  const patch = sent.find((s) => s.method === "PATCH" && (s.body as { streetAddress?: string }).streetAddress);
  expect(patch?.body).toEqual({ label: "Nhà", recipientName: "Khách kiểm thử", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "14 Nguyễn Trãi" });

  // Delete asks first.
  await box.getByRole("button", { name: "Xóa: Nhà" }).click();
  await expect(box.getByText("Xóa địa chỉ này?")).toBeVisible();
  await box.getByRole("button", { name: "Xóa", exact: true }).click();
  await expect(box.getByRole("status")).toHaveText("Đã xóa địa chỉ.");
  await expect(box.getByText("14 Nguyễn Trãi")).toHaveCount(0);
  await expect(box.getByText("1/10 địa chỉ")).toBeVisible();
});

test("AB2 a full book says so; a ward no longer in the list asks to be edited", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const stale = row({ ...home, label: "Cũ", provinceCode: "79", wardCode: "99999" }, false);
  await book(page, [row(home, true), stale, ...Array.from({ length: 8 }, (_, n) => row({ ...home, label: `Kho ${n + 1}` }, false))]);
  await page.goto("/account");
  await waitForHydration(page, api);
  const box = section(page);
  await expect(box.getByText("10/10 địa chỉ")).toBeVisible();
  await expect(box.getByText("Đã đủ 10 địa chỉ. Xóa bớt để thêm địa chỉ mới.")).toBeVisible();
  await expect(box.getByRole("button", { name: "Thêm địa chỉ" })).toHaveCount(0);
  const old = box.locator(`li[data-address-id='${stale.id}']`);
  await expect(old.getByText("Phường/xã này không còn trong danh mục. Hãy sửa lại trước khi dùng.")).toBeVisible();
  await expect(old.getByRole("button", { name: "Đặt làm mặc định" })).toHaveCount(0);
  // Editing it starts with no ward chosen.
  await old.getByRole("button", { name: "Sửa: Cũ" }).click();
  await expect(old.getByLabel("Phường/Xã", { exact: true })).toHaveValue("");
});

test("AB3 an admin has no address book on the account page", async ({ page, context }) => {
  const admin = { ...USER, role: "ADMIN" as const };
  const api = await installApi(context, { hasSession: true, refresh: () => ({ status: 200, json: { ...token(), user: admin } }) });
  await page.route("**/api/v1/users/me", (route) => route.fulfill({ status: 200, json: admin, headers: { "Cache-Control": "no-store" } }));
  const { sent } = await book(page);
  await page.goto("/account");
  await waitForHydration(page, api);
  await expect(page.getByText("Quản trị viên")).toBeVisible();
  await expect(page.getByText("Sổ địa chỉ")).toHaveCount(0);
  expect(sent).toHaveLength(0);
});

async function checkoutPage(page: Page) {
  const orders: unknown[] = [];
  await page.addInitScript((items) => sessionStorage.setItem("commerce.cart.v1", JSON.stringify(items)), quoted.items.map((i: { productId: string; quantity: number }) => ({ productId: i.productId, quantity: i.quantity })));
  await page.route("**/api/v1/orders**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/orders/quote") return route.fulfill({ status: 200, json: quoted });
    if (path === "/api/v1/orders" && route.request().method() === "POST") { orders.push(route.request().postDataJSON()); return route.fulfill({ status: 202, json: accepted }); }
    return route.fulfill({ status: 404, json: { code: "NOT_FOUND", message: "test", requestId: "ui-test" } });
  });
  return orders;
}

test("AB4 checkout fills in the default address and sends its codes", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const other = row({ ...home, label: "Công ty", recipientName: "Người khác", provinceCode: "01", wardCode: "00166", streetAddress: "45 Cầu Giấy" }, false);
  await book(page, [other, row(home, true)]);
  const orders = await checkoutPage(page);
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await expect(page.getByLabel("Họ tên người nhận")).toHaveValue("Khách kiểm thử");
  await expect(page.getByLabel("Tỉnh/Thành phố")).toHaveValue("79");
  await expect(page.getByLabel("Phường/Xã", { exact: true })).toHaveValue("26743");
  // A saved address is not offered for saving again.
  await expect(page.getByLabel("Lưu địa chỉ này vào sổ địa chỉ")).toHaveCount(0);
  await page.getByLabel("Địa chỉ đã lưu").selectOption({ label: "Công ty · 45 Cầu Giấy, Phường Cầu Giấy, Thành phố Hà Nội" });
  await expect(page.getByLabel("Số nhà, tên đường")).toHaveValue("45 Cầu Giấy");
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`, { timeout: 20_000 });
  expect((orders[0] as { recipient: unknown }).recipient).toEqual({ name: "Người khác", phone: "0900000001", provinceCode: "01", wardCode: "00166", streetAddress: "45 Cầu Giấy" });
});

test("AB5 a new address typed at checkout can be kept, and a failed save does not stop the order", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  const { sent } = await book(page);
  const orders = await checkoutPage(page);
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await page.getByLabel("Họ tên người nhận").fill("Khách kiểm thử");
  await page.getByLabel("Số điện thoại").fill("0900000001");
  await page.getByLabel("Tỉnh/Thành phố").selectOption("79");
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption("26743");
  await page.getByLabel("Số nhà, tên đường").fill("12 Nguyễn Trãi");
  await page.getByLabel("Lưu địa chỉ này vào sổ địa chỉ").check();
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`, { timeout: 20_000 });
  expect(sent.find((s) => s.method === "POST")?.body).toEqual({ label: null, recipientName: "Khách kiểm thử", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi" });
  expect(orders).toHaveLength(1);
});

test("AB6 the order still goes when the address book cannot save", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  await page.route("**/api/v1/users/me/addresses", (route) => route.request().method() === "GET"
    ? route.fulfill({ status: 200, json: { items: [], limit: 10 } })
    : route.fulfill({ status: 503, json: { code: "DEPENDENCY_UNAVAILABLE", message: "test", requestId: "ui-test" } }));
  const orders = await checkoutPage(page);
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await page.getByLabel("Họ tên người nhận").fill("Khách kiểm thử");
  await page.getByLabel("Số điện thoại").fill("0900000001");
  await page.getByLabel("Tỉnh/Thành phố").selectOption("79");
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption("26743");
  await page.getByLabel("Số nhà, tên đường").fill("12 Nguyễn Trãi");
  await page.getByLabel("Lưu địa chỉ này vào sổ địa chỉ").check();
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`, { timeout: 20_000 });
  expect(orders).toHaveLength(1);
});

test("AB6 an unverified customer is asked to verify the email and cannot place the order (DEC-33)", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, user: { ...USER, emailVerified: false } });
  await book(page, [row(home, true)]);
  const orders = await checkoutPage(page);
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await expect(page.getByRole("region", { name: "Email chưa được xác minh" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(page.getByRole("button", { name: /Đặt hàng ·/ })).toBeDisabled();
  expect(orders).toHaveLength(0);
});
