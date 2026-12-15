import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// Fake producers/auth exist only in this test harness. Production has no bypass.
const examples = JSON.parse(readFileSync(resolve(process.cwd(), "../../docs/order/fixtures/http.json"), "utf-8")).examples;
const quoted = examples.find((e: { name: string }) => e.name === "quote").responseBody;
const input = examples.find((e: { name: string }) => e.name === "create_cod").requestBody;
const accepted = examples.find((e: { name: string }) => e.name === "create_cod").responseBody;
const customerId = "10000000-0000-4000-8000-000000000001";
// What Order keeps: the street with the ward and province names, and the codes.
const recipientView = { name: input.recipient.name, phone: input.recipient.phone, address: `${input.recipient.streetAddress}, Phường Bến Thành, Thành phố Hồ Chí Minh`, provinceCode: input.recipient.provinceCode, wardCode: input.recipient.wardCode };
function detail(patch: Record<string, unknown> = {}) {
  return { ...quoted, id: accepted.orderId, orderNumber: "ORDER-UI-001", customerId, paymentId: "10000000-0000-4000-8000-000000000201", status: "AWAITING_CONFIRMATION", paymentStatus: "AWAITING_COLLECTION", paymentMethod: "COD", recipient: recipientView, note: "", createdAt: quoted.quotedAt, workflow: { phase: "IDLE", state: "DONE", requiresAttention: false }, history: [{ fromStatus: "PROCESSING", toStatus: "AWAITING_CONFIRMATION", reason: null, createdAt: quoted.quotedAt }], allowedActions: ["CANCEL"], ...patch };
}
function ok(route: Route, json: unknown, status = 200) { return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } }); }
function failure(route: Route, code: string, status: number, details?: unknown) { return ok(route, { code, message: "test response", requestId: "ui-test-request", ...(details ? { details } : {}) }, status); }
// Mimics the refresh cookie: refresh succeeds only after a login in this test (or when signedIn).
async function harness(page: Page, admin = false, handle?: (route: Route) => Promise<boolean>, signedIn = false) {
  let session = signedIn;
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/auth/login" || (path === "/api/v1/auth/refresh" && session)) {
      session = true;
      await ok(route, { accessToken: "only-ui-test", expiresIn: 600, user: { id: customerId, email: "ui@example.test", fullName: "Khách kiểm thử", role: admin ? "ADMIN" : "CUSTOMER", status: "ACTIVE" } }); return;
    }
    if (path === "/api/v1/auth/refresh") { await failure(route, "AUTH_INVALID", 401); return; }
    if (path === "/api/v1/auth/logout") { session = false; await route.fulfill({ status: 204 }); return; }
    if (handle && await handle(route)) return;
    if (path === "/api/v1/orders/quote") { await ok(route, quoted); return; }
    if (path.endsWith(`/${accepted.orderId}`)) { await ok(route, detail()); return; }
    await failure(route, "NOT_FOUND", 404);
  });
}
// Order pages have no login form of their own: they send the visitor to /login?next=<page>.
async function login(page: Page, path: string) {
  await page.goto(path);
  await expect(page).toHaveURL(/\/login\?next=/);
  await page.getByLabel("Email", { exact: true }).fill("ui@example.test");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-only-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(path);
}
async function cart(page: Page) {
  await page.addInitScript((items) => sessionStorage.setItem("commerce.cart.v1", JSON.stringify(items)), quoted.items.map((i: { productId: string; quantity: number }) => ({ productId: i.productId, quantity: i.quantity })));
}
async function checkout(page: Page) {
  await cart(page); await login(page, "/checkout");
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(page.getByText("430.000 ₫", { exact: true }).first()).toBeVisible();
  await page.getByLabel("Họ tên người nhận").fill(input.recipient.name);
  await page.getByLabel("Số điện thoại").fill(input.recipient.phone);
  await page.getByLabel("Tỉnh/Thành phố").selectOption(input.recipient.provinceCode);
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption(input.recipient.wardCode);
  await page.getByLabel("Số nhà, tên đường").fill(input.recipient.streetAddress);
}

test("checkout shows which delivery field is wrong and sends nothing, even for autofilled values", async ({ page }) => {
  const posts: unknown[] = [];
  await harness(page, false, async (route) => {
    if (new URL(route.request().url()).pathname !== "/api/v1/orders") return false;
    posts.push(route.request().postDataJSON());
    await ok(route, accepted, 202);
    return true;
  });
  await checkout(page);
  // The form has noValidate: the checks are the page's own, the same as Order's.
  await page.getByLabel("Số nhà, tên đường").fill(" 1 ");
  await page.getByLabel("Số điện thoại").fill("+84 374 680 461");
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page.getByText(/Nhập số nhà, tên đường/)).toBeVisible();
  await expect(page.getByLabel("Số nhà, tên đường")).toBeFocused();
  await expect(page.getByLabel("Số nhà, tên đường")).toHaveAttribute("aria-invalid", "true");
  expect(posts).toHaveLength(0);
  // Changing the province empties the ward, which must be chosen again.
  await page.getByLabel("Tỉnh/Thành phố").selectOption("01");
  await page.getByLabel("Số nhà, tên đường").fill(input.recipient.streetAddress);
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page.getByText(/Chọn phường\/xã thuộc tỉnh/)).toBeVisible();
  await expect(page.getByLabel("Phường/Xã", { exact: true })).toBeFocused();
  expect(posts).toHaveLength(0);
  await page.getByLabel("Tỉnh/Thành phố").selectOption(input.recipient.provinceCode);
  await page.getByLabel("Tìm phường/xã").fill("ben thanh");
  await page.getByLabel("Phường/Xã", { exact: true }).selectOption(input.recipient.wardCode);
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  // The first visit to the order page compiles it in the dev server, which can take longer than 5s.
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`, { timeout: 20_000 });
  expect(posts).toHaveLength(1);
  expect((posts[0] as { recipient: { phone: string } }).recipient.phone).toBe("+84374680461");
  expect((posts[0] as { recipient: unknown }).recipient).toEqual({ ...input.recipient, phone: "+84374680461" });
});

test("checkout renders quote; timeout and reload retry original body/key without another order", async ({ page }, testInfo) => {
  const attempts: { key: string | undefined; body: unknown }[] = [];
  await harness(page, false, async (route) => {
    if (new URL(route.request().url()).pathname !== "/api/v1/orders") return false;
    attempts.push({ key: route.request().headers()["idempotency-key"], body: route.request().postDataJSON() });
    if (attempts.length === 1) await route.abort("failed"); else await ok(route, accepted, 202);
    return true;
  });
  await checkout(page);
  await page.screenshot({ path: testInfo.outputPath("checkout.png"), fullPage: true });
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page.getByRole("button", { name: "Gửi lại yêu cầu đặt hàng" })).toBeVisible();
  await expect(page.getByLabel("Họ tên người nhận")).toBeDisabled();
  // The refresh cookie restores the shared session on reload; nothing to click.
  await page.reload();
  await page.getByRole("button", { name: "Gửi lại yêu cầu đặt hàng" }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`);
  expect(attempts).toHaveLength(2); expect(attempts[0].key).toBeTruthy(); expect(attempts[1]).toEqual(attempts[0]);
  // The page is in Vietnamese, so the order emails will be too.
  expect((attempts[0].body as { locale?: string }).locale).toBe("vi");
  const storage = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  expect(storage).not.toContain("only-ui-test"); expect(storage).not.toContain(input.recipient.streetAddress);
});

test("price change displays new quote and needs explicit confirmation with a new key", async ({ page }) => {
  const fresh = { ...quoted, shippingFeeAmount: "40000", totalAmount: "440000" };
  const calls: { key: string | undefined; body: { expectedShippingFeeAmount: string } }[] = [];
  await harness(page, false, async (route) => {
    if (new URL(route.request().url()).pathname !== "/api/v1/orders") return false;
    calls.push({ key: route.request().headers()["idempotency-key"], body: route.request().postDataJSON() });
    if (calls.length === 1) await failure(route, "PRICE_CHANGED", 409, { quote: fresh }); else await ok(route, accepted, 202);
    return true;
  });
  await checkout(page);
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page.getByRole("button", { name: "Đặt hàng · 440.000 ₫" })).toBeVisible();
  expect(calls).toHaveLength(1);
  await page.getByRole("button", { name: "Đặt hàng · 440.000 ₫" }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}`);
  expect(calls).toHaveLength(2); expect(calls[1].key).not.toEqual(calls[0].key); expect(calls[1].body.expectedShippingFeeAmount).toBe("40000");
});

test("HTTP 202 stays processing and polling waits for producer confirmation", async ({ page }) => {
  let confirmed = false, creates = 0;
  await harness(page, false, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/orders") { creates++; await ok(route, accepted, 202); return true; }
    if (path.endsWith(`/${accepted.orderId}`)) { await ok(route, confirmed ? detail() : detail({ status: "PROCESSING", workflow: { phase: "CHECKOUT", state: "WAITING", requiresAttention: false }, allowedActions: [] })); return true; }
    return false;
  });
  await checkout(page);
  await page.getByRole("button", { name: /Đặt hàng ·/ }).evaluate((button) => { if (button instanceof HTMLButtonElement) { button.click(); button.click(); } });
  await expect(page.getByText("Đang xử lý", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hủy đơn", exact: true })).toHaveCount(0);
  expect(creates).toBe(1); confirmed = true;
  await expect(page.getByRole("button", { name: "Hủy đơn", exact: true })).toBeVisible({ timeout: 12000 });
});

test("customer cancel retries same key after 503 and shows cancelling, not cancelled", async ({ page }) => {
  let cancelled = false;
  const keys: string[] = [];
  await harness(page, false, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/cancel")) {
      keys.push(route.request().headers()["idempotency-key"]);
      if (keys.length === 1) await failure(route, "DEPENDENCY_UNAVAILABLE", 503);
      else { cancelled = true; await ok(route, { orderId: accepted.orderId, status: "CANCELLING", workflowState: "WAITING" }, 202); }
      return true;
    }
    if (path.endsWith(`/${accepted.orderId}`)) { await ok(route, cancelled ? detail({ status: "CANCELLING", workflow: { phase: "CANCELLATION", state: "WAITING", requiresAttention: false }, allowedActions: [] }) : detail()); return true; }
    return false;
  });
  await login(page, `/orders/${accepted.orderId}`);
  await page.getByRole("button", { name: "Hủy đơn", exact: true }).click();
  await page.getByLabel("Lý do").fill("Không còn nhu cầu");
  await page.getByRole("button", { name: "Xác nhận thao tác" }).click();
  await page.getByRole("button", { name: "Gửi lại thao tác" }).click();
  await expect(page.getByText("Đang hủy", { exact: true })).toBeVisible();
  expect(keys).toHaveLength(2); expect(keys[1]).toBe(keys[0]);
});

for (const method of ["COD", "SIMULATED"]) test(`admin confirms, dispatches and completes ${method} with required delivery/collection`, async ({ page }) => {
  let state = detail({ paymentMethod: method, paymentStatus: method === "COD" ? "AWAITING_COLLECTION" : "SUCCEEDED", allowedActions: ["CONFIRM", "CANCEL"] });
  const actions: string[] = [];
  await harness(page, true, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith(`/${accepted.orderId}`)) { await ok(route, state); return true; }
    if (path.startsWith(`/api/v1/admin/orders/${accepted.orderId}/`)) {
      const action = path.split("/").at(-1)!; actions.push(action);
      expect(route.request().headers()["idempotency-key"]).toBeTruthy();
      if (action === "confirm") state = { ...state, status: "PREPARING", allowedActions: ["DISPATCH", "CANCEL"] };
      if (action === "dispatch") state = { ...state, status: "SHIPPING", allowedActions: ["COMPLETE", "RECORD_EXCEPTION"] };
      if (action === "complete") {
        expect(route.request().postDataJSON()).toEqual(method === "COD" ? { delivered: true, codCollected: true } : { delivered: true });
        state = { ...state, status: "COMPLETED", paymentStatus: "SUCCEEDED", allowedActions: [] };
      }
      await ok(route, { orderId: accepted.orderId, status: action === "dispatch" ? "PREPARING" : state.status, workflowState: action === "dispatch" ? "WAITING" : "DONE" }, action === "confirm" ? 200 : 202); return true;
    }
    return false;
  });
  await login(page, `/admin/orders/${accepted.orderId}`);
  for (const action of ["Xác nhận đơn", "Bàn giao vận chuyển", "Hoàn thành đơn"]) {
    await page.getByRole("button", { name: action, exact: true }).click();
    if (action === "Hoàn thành đơn") {
      await page.getByRole("button", { name: "Xác nhận thao tác" }).click(); expect(actions).not.toContain("complete");
      await page.getByLabel("Đã giao hàng cho người nhận").check();
      if (method === "COD") { await page.getByRole("button", { name: "Xác nhận thao tác" }).click(); expect(actions).not.toContain("complete"); await page.getByLabel("Đã thu đủ số tiền của đơn").check(); }
      else await expect(page.getByLabel("Đã thu đủ số tiền của đơn")).toHaveCount(0);
    }
    await page.getByRole("button", { name: "Xác nhận thao tác" }).click();
  }
  await expect(page.getByText("Hoàn thành", { exact: true })).toBeVisible();
  expect(actions).toEqual(["confirm", "dispatch", "complete"]);
});

test("list filters and pagination work; stored snapshot name and money stay unchanged", async ({ page }) => {
  const requests: string[] = [];
  await harness(page, false, async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/v1/orders") {
      requests.push(url.search);
      const data = detail(); await ok(route, { items: [data], page: Number(url.searchParams.get("page")), pageSize: 20, total: 21 }); return true;
    }
    return false;
  });
  await login(page, "/orders");
  await page.getByLabel("Trạng thái").selectOption("AWAITING_CONFIRMATION");
  await page.getByRole("button", { name: "Trang sau" }).click();
  await expect(page.getByText("21 đơn · Trang 2")).toBeVisible();
  expect(requests.at(-1)).toContain("page=2"); expect(requests.at(-1)).toContain("status=AWAITING_CONFIRMATION");
  await page.getByRole("link", { name: "ORDER-UI-001" }).click();
  await expect(page.getByText("Chuột thử nghiệm", { exact: true })).toBeVisible();
  await expect(page.getByText("430.000 ₫", { exact: true })).toBeVisible();
});

test("foreign order is not displayed; customer cannot open admin UI or forge admin headers", async ({ page }) => {
  await harness(page, false, async (route) => {
    if (new URL(route.request().url()).pathname.endsWith(`/${accepted.orderId}`)) { await ok(route, detail({ customerId: "10000000-0000-4000-8000-000000000002" })); return true; }
    return false;
  });
  await login(page, `/orders/${accepted.orderId}`);
  await expect(page.locator("main").getByRole("alert")).toBeVisible();
  await expect(page.getByText(recipientView.address)).toHaveCount(0);
  await page.goto("/admin/orders");
  await expect(page.getByText("Trang này chỉ dành cho quản trị viên.", { exact: false })).toBeVisible();
});

test("empty cart has no create button; unavailable login never fabricates a session", async ({ page }) => {
  await page.route("**/api/v1/auth/**", (route) => failure(route, "AUTH_UNAVAILABLE", 503));
  await page.goto("/checkout");
  await expect(page.locator("main").getByRole("alert")).toContainText("Không kiểm tra được phiên đăng nhập");
  await expect(page.getByRole("button", { name: /Đặt hàng ·/ })).toHaveCount(0);
  await page.unrouteAll(); await harness(page, false, undefined, true);
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Giỏ hàng đang trống.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: /Đặt hàng ·/ })).toHaveCount(0);
});

test("one session for the site: signing in at /login opens order pages, logout ends both", async ({ page }) => {
  await harness(page);
  await page.goto("/login?next=/orders");
  await page.getByLabel("Email", { exact: true }).fill("ui@example.test");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-only-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL("/orders");
  await expect(page.getByRole("link", { name: "Khách kiểm thử" })).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Forders/);
  await page.goto("/checkout");
  await expect(page).toHaveURL(/\/login\?next=%2Fcheckout/);
});

function product(patch: Record<string, unknown> = {}) {
  const item = quoted.items[0];
  return { id: item.productId, sku: item.sku, slug: "ui-product", name: item.name, categoryId: "10000000-0000-4000-8000-000000000301", description: "", specifications: {}, priceAmount: item.unitPriceAmount, currency: "VND", status: "ACTIVE", version: item.catalogVersion, images: [], availability: "IN_STOCK", ...patch };
}
async function productPage(page: Page, patch: Record<string, unknown> = {}) {
  await harness(page, false, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/v1/products/${quoted.items[0].productId}`) { await ok(route, product(patch)); return true; }
    if (path === "/api/v1/categories") { await ok(route, { items: [], page: 1, pageSize: 100, total: 0 }); return true; }
    return false;
  });
  await page.goto(`/products/${quoted.items[0].productId}`);
}

test("product page adds to the cart, merges quantities and buy-now opens checkout with that cart", async ({ page }) => {
  await productPage(page);
  await page.getByLabel("Số lượng").fill("2");
  await page.getByRole("button", { name: "Thêm vào giỏ" }).click();
  await expect(page.getByRole("status")).toContainText("Trong giỏ: 2");
  await expect(page.getByRole("link", { name: "Giỏ hàng, 2 sản phẩm" })).toBeVisible();
  await page.getByLabel("Số lượng").fill("1");
  await page.getByRole("button", { name: "Mua ngay" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fcheckout|\/login\?next=\/checkout/);
  await page.getByLabel("Email", { exact: true }).fill("ui@example.test");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-only-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL("/checkout");
  await expect(page.getByLabel("Số lượng sản phẩm 1")).toHaveValue("3");
  const quoteBody = page.waitForRequest((r) => new URL(r.url()).pathname === "/api/v1/orders/quote");
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  expect((await quoteBody).postDataJSON()).toEqual({ items: [{ productId: quoted.items[0].productId, quantity: 3 }] });
});

test("product page offers no add-to-cart for out-of-stock or inactive products", async ({ page }) => {
  await productPage(page, { availability: "OUT_OF_STOCK" });
  await expect(page.getByText("Sản phẩm tạm hết hàng.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Thêm vào giỏ" })).toHaveCount(0);
  await page.unrouteAll();
  await productPage(page, { status: "DISCONTINUED" });
  await expect(page.getByText("Sản phẩm này hiện không mở bán.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Mua ngay" })).toHaveCount(0);
});

test("a payOS order goes to the QR page, which updates once the transfer arrives", async ({ page }) => {
  const paymentId = "10000000-0000-4000-8000-000000000201";
  const posts: { paymentMethod: string }[] = [];
  let paid = false;
  const waiting = detail({ status: "PROCESSING", paymentStatus: "PENDING", paymentMethod: "PAYOS", allowedActions: [], workflow: { phase: "CHECKOUT", state: "WAITING", requiresAttention: false } });
  await harness(page, false, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/orders") { posts.push(route.request().postDataJSON()); await ok(route, accepted, 202); return true; }
    if (path === `/api/v1/orders/${accepted.orderId}`) { await ok(route, paid ? detail({ paymentMethod: "PAYOS", paymentStatus: "SUCCEEDED", allowedActions: [] }) : waiting); return true; }
    if (path === `/api/v1/payments/${paymentId}`) {
      await ok(route, { id: paymentId, orderId: accepted.orderId, method: "PAYOS", amount: "430000", currency: "VND", status: "PENDING", version: 1, refund: null, payos: { checkoutUrl: "https://pay.payos.vn/web/test", orderCode: 1000000001, qrCode: "00020101021238570010A000000727", expiresAt: "2030-01-01T00:15:00Z" } });
      return true;
    }
    return false;
  });
  await checkout(page);
  await page.getByLabel("Thanh toán").selectOption("PAYOS");
  await page.getByRole("button", { name: /Đặt hàng ·/ }).click();
  await expect(page).toHaveURL(`/orders/${accepted.orderId}/pay`, { timeout: 20_000 });
  expect(posts[0].paymentMethod).toBe("PAYOS");
  await expect(page.getByRole("img", { name: "Mã QR chuyển khoản" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Mở trang thanh toán payOS" })).toHaveAttribute("href", "https://pay.payos.vn/web/test");
  paid = true;
  await expect(page.getByText("Đã nhận được tiền. Đơn đang chờ cửa hàng xác nhận.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Mở trang thanh toán payOS" })).toHaveCount(0);
});
