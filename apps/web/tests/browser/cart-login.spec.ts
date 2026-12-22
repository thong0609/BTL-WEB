import { expect, test, type Page, type Route } from "@playwright/test";

// AT-04: Cart contents added while anonymous stay intact after signing in.
// All API responses are intercepted in the browser; no backend or database is used.

const CATEGORY_ID = "10000000-0000-4000-8000-000000000001";
const CUSTOMER_ID = "10000000-0000-4000-8000-000000000044";

const KEYBOARD = {
  id: "70000000-0000-4000-8000-000000000101",
  sku: "KB-AT04-01",
  slug: "ban-phim-co-at04",
  name: "Bàn phím cơ AT04",
  categoryId: CATEGORY_ID,
  description: "Bàn phím cơ không dây 75%.",
  specifications: { "Kết nối": "USB-C, Bluetooth" },
  priceAmount: "1200000",
  compareAtPriceAmount: null,
  saleEndsAt: null,
  currency: "VND",
  status: "ACTIVE",
  version: 2,
  availability: "IN_STOCK",
  images: [],
};

const MOUSE = {
  id: "70000000-0000-4000-8000-000000000102",
  sku: "MS-AT04-02",
  slug: "chuot-khong-day-at04",
  name: "Chuột không dây AT04",
  categoryId: CATEGORY_ID,
  description: "Chuột công thái học cảm biến quang học.",
  specifications: { DPI: "16000" },
  priceAmount: "550000",
  compareAtPriceAmount: null,
  saleEndsAt: null,
  currency: "VND",
  status: "ACTIVE",
  version: 1,
  availability: "IN_STOCK",
  images: [],
};

const PRODUCTS = [KEYBOARD, MOUSE];

function ok(route: Route, json: unknown, status = 200) {
  return route.fulfill({ status, json, headers: { "Cache-Control": "no-store" } });
}

async function installStoreStub(page: Page) {
  let signedIn = false;
  const quoteBodies: unknown[] = [];

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;

    if (path === "/api/v1/auth/login" && request.method() === "POST") {
      signedIn = true;
      await ok(route, {
        accessToken: "only-at04-test-token",
        expiresIn: 600,
        user: {
          id: CUSTOMER_ID,
          email: "at04@example.test",
          fullName: "Khách AT04",
          role: "CUSTOMER",
          status: "ACTIVE",
          emailVerified: true,
        },
      });
      return;
    }
    if (path === "/api/v1/auth/refresh" && request.method() === "POST") {
      if (signedIn) {
        await ok(route, {
          accessToken: "only-at04-test-token",
          expiresIn: 600,
          user: {
            id: CUSTOMER_ID,
            email: "at04@example.test",
            fullName: "Khách AT04",
            role: "CUSTOMER",
            status: "ACTIVE",
            emailVerified: true,
          },
        });
      } else {
        await ok(route, { code: "AUTH_INVALID", message: "test", requestId: "at04" }, 401);
      }
      return;
    }
    if (path === "/api/v1/categories") {
      await ok(route, {
        items: [{ id: CATEGORY_ID, name: "Phụ kiện", slug: "phu-kien", description: "", isVisible: true }],
        page: 1,
        pageSize: 100,
        total: 1,
      });
      return;
    }
    if (path === "/api/v1/users/me/addresses") {
      await ok(route, { items: [] });
      return;
    }
    for (const product of PRODUCTS) {
      if (path === `/api/v1/products/by-slug/${product.slug}` || path === `/api/v1/products/${product.id}`) {
        await ok(route, product);
        return;
      }
      if (path === `/api/v1/products/${product.id}/related`) {
        await ok(route, { items: [] });
        return;
      }
      if (path === `/api/v1/products/${product.id}/reviews` || path === `/api/v1/products/${product.id}/questions`) {
        await ok(route, { items: [], page: 1, pageSize: 10, total: 0 });
        return;
      }
    }
    if (path === "/api/v1/reviews/summary") {
      await ok(route, { items: [] });
      return;
    }
    if (path === "/api/v1/orders/quote" && request.method() === "POST") {
      const body = request.postDataJSON() as { items: { productId: string; quantity: number }[] };
      quoteBodies.push(body);
      const items = body.items.map((line) => {
        const product = PRODUCTS.find((p) => p.id === line.productId)!;
        const unit = BigInt(product.priceAmount);
        return {
          productId: product.id,
          quantity: line.quantity,
          sku: product.sku,
          name: product.name,
          unitPriceAmount: product.priceAmount,
          lineTotalAmount: (unit * BigInt(line.quantity)).toString(),
          catalogVersion: product.version,
        };
      });
      const subtotal = items.reduce((acc, item) => acc + BigInt(item.lineTotalAmount), BigInt(0));
      const shipping = BigInt(30000);
      await ok(route, {
        items,
        subtotalAmount: subtotal.toString(),
        shippingFeeAmount: shipping.toString(),
        discountAmount: "0",
        couponCode: null,
        totalAmount: (subtotal + shipping).toString(),
        currency: "VND",
        quotedAt: "2026-12-22T12:00:00Z",
        shippingZone: "OTHER_REGION",
        freeShippingMinSubtotalAmount: null,
      });
      return;
    }

    await ok(route, { code: "NOT_FOUND", message: "test", requestId: "at04" }, 404);
  });

  return { quoteBodies };
}

test("AT-04 cart items and merged quantities added anonymously survive checkout login redirect", async ({ page }) => {
  const { quoteBodies } = await installStoreStub(page);

  await page.goto(`/products/${KEYBOARD.slug}`);
  await expect(page.getByRole("heading", { name: KEYBOARD.name, level: 1 })).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Số lượng").fill("2");
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Trong giỏ: 2 sản phẩm này." })).toBeVisible();

  await page.goto(`/products/${MOUSE.slug}`);
  await expect(page.getByRole("heading", { name: MOUSE.name, level: 1 })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Trong giỏ: 2 sản phẩm này." })).toBeVisible();

  // Clicking "Xem giỏ hàng" navigates to /checkout, which redirects an anonymous visitor to /login.
  await page.getByRole("link", { name: "Xem giỏ hàng", exact: true }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fcheckout/);

  await page.getByLabel("Email", { exact: true }).fill("at04@example.test");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-only-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL("/checkout");

  // Both products and their merged quantities remain intact after sign-in.
  const storedCart = await page.evaluate(() => JSON.parse(sessionStorage.getItem("commerce.cart.v1") ?? "[]"));
  expect(storedCart).toEqual([
    { productId: KEYBOARD.id, quantity: 2 },
    { productId: MOUSE.id, quantity: 2 },
  ]);
  await expect(page.getByText(KEYBOARD.name)).toBeVisible();
  await expect(page.getByText(MOUSE.name)).toBeVisible();

  // Requesting a quote submits the exact preserved cart lines (2 * 1,200,000 + 2 * 550,000 + 30,000 = 3,530,000).
  await page.getByRole("button", { name: "Xem giá và phí giao hàng" }).click();
  await expect(page.getByText("3.530.000 ₫", { exact: true }).first()).toBeVisible();
  expect(quoteBodies).toHaveLength(1);
  expect(quoteBodies[0]).toMatchObject({
    items: [
      { productId: KEYBOARD.id, quantity: 2 },
      { productId: MOUSE.id, quantity: 2 },
    ],
  });
});

test("AT-04 signing in from /login directly preserves previously added browser cart", async ({ page }) => {
  await installStoreStub(page);

  await page.goto(`/products/${KEYBOARD.slug}`);
  await expect(page.getByRole("heading", { name: KEYBOARD.name, level: 1 })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Thêm vào giỏ", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Trong giỏ: 1 sản phẩm này." })).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill("at04@example.test");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-only-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);

  await page.goto("/checkout");
  await expect(page.getByText(KEYBOARD.name)).toBeVisible();
  const storedCart = await page.evaluate(() => JSON.parse(sessionStorage.getItem("commerce.cart.v1") ?? "[]"));
  expect(storedCart).toEqual([{ productId: KEYBOARD.id, quantity: 1 }]);
});
