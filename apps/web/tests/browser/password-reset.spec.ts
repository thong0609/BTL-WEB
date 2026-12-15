import { expect, test } from "@playwright/test";
import { USER, apiError, installApi, waitForHydration } from "./auth-harness";

// Forgotten password pages against stubs: no Identity behind them.

const TOKEN = "A".repeat(20) + "_-" + "z".repeat(21);
const NEW_PASSWORD = "a brand new passphrase";
const SEND = { name: "Gửi link đặt lại", exact: true } as const;
const SAVE = { name: "Đặt mật khẩu mới", exact: true } as const;
const LINK_DEAD = "Link không hợp lệ, đã dùng hoặc đã hết hạn. Hãy yêu cầu link mới.";

test("P1 login links to the forgot page, which sends the email and the page language once", async ({ page, context }) => {
  const api = await installApi(context);
  await page.goto("/login");
  await waitForHydration(page, api);
  await page.getByRole("link", { name: "Quên mật khẩu?" }).click();
  await expect(page).toHaveURL("/forgot-password");

  await page.getByLabel("Email", { exact: true }).fill(`  ${USER.email} `);
  await page.getByRole("button", SEND).dblclick();
  await expect(page.getByRole("status")).toContainText(`Nếu ${USER.email} có tài khoản`);
  expect(api.find("POST", "/auth/password/forgot").map((call) => call.body)).toEqual([
    { email: USER.email, locale: "vi" },
  ]);
});

test("P2 forgot: a bad email is caught before any request; the limit is explained", async ({ page, context }) => {
  const api = await installApi(context, {
    forgot: () => ({
      status: 429,
      json: { code: "RATE_LIMITED", message: "x", requestId: "r", details: { retryAfterSeconds: 1200 } },
    }),
  });
  await page.goto("/forgot-password");
  await waitForHydration(page, api);
  await page.getByRole("button", SEND).click();
  await expect(page.locator("#forgot-email")).toBeFocused();
  expect(api.count("POST", "/auth/password/forgot")).toBe(0);
  await page.getByLabel("Email", { exact: true }).fill(USER.email);
  await page.getByRole("button", SEND).click();
  await expect(page.getByText("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 20 phút.")).toBeVisible();
});

test("P3 reset: the token leaves the address bar, the password is set, login says so", async ({ page, context }) => {
  const api = await installApi(context);
  await page.goto(`/reset-password#token=${TOKEN}`);
  await waitForHydration(page, api);
  await expect(page).toHaveURL("/reset-password");
  expect(await page.evaluate(() => window.location.hash)).toBe("");

  await page.getByLabel("Mật khẩu mới", { exact: true }).fill(NEW_PASSWORD);
  await page.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill("not the same one");
  await page.getByRole("button", SAVE).click();
  await expect(page.getByText("Mật khẩu nhập lại chưa khớp.")).toBeVisible();
  expect(api.count("POST", "/auth/password/reset")).toBe(0);

  await page.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill(NEW_PASSWORD);
  await page.getByRole("button", SAVE).click();
  await expect(page).toHaveURL("/login?reset=1");
  await expect(page.getByText("Đã đặt mật khẩu mới. Hãy đăng nhập bằng mật khẩu mới.")).toBeVisible();
  expect(api.find("POST", "/auth/password/reset").map((call) => call.body)).toEqual([
    { token: TOKEN, password: NEW_PASSWORD },
  ]);
});

test("P4 reset: a dead link says so and offers a new one", async ({ page, context }) => {
  const api = await installApi(context, { reset: () => apiError(400, "RESET_LINK_INVALID") });
  await page.goto(`/reset-password#token=${TOKEN}`);
  await waitForHydration(page, api);
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill(NEW_PASSWORD);
  await page.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill(NEW_PASSWORD);
  await page.getByRole("button", SAVE).click();
  await expect(page.getByText(LINK_DEAD)).toBeVisible();
  await page.getByRole("link", { name: "Yêu cầu link mới" }).click();
  await expect(page).toHaveURL("/forgot-password");
});

test("P5 reset without a token shows no form and sends nothing", async ({ page, context }) => {
  const api = await installApi(context);
  await page.goto("/reset-password");
  await waitForHydration(page, api);
  await expect(page.getByText("Không tìm thấy link đặt lại trong địa chỉ này.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", SAVE)).toHaveCount(0);
  expect(api.count("POST", "/auth/password/reset")).toBe(0);
});
