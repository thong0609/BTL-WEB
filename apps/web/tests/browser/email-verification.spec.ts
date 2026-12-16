import { expect, test } from "@playwright/test";
import { USER, apiError, installApi, waitForHydration } from "./auth-harness";

// Email verification (DEC-33). Identity is faked by the auth harness.

const UNVERIFIED = { ...USER, emailVerified: false };
const TOKEN = "v".repeat(43);

test("V1 an unverified customer sees the notice on the account page and asks for a new link", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, user: UNVERIFIED, resend: (n) => (n === 1 ? { status: 202 } : apiError(429, "RATE_LIMITED")) });
  await page.goto("/account");
  await waitForHydration(page, api);
  const notice = page.getByRole("region", { name: "Email chưa được xác minh" });
  await expect(notice).toBeVisible({ timeout: 30_000 });
  await expect(notice).toContainText(USER.email);
  await expect(page.getByText("(Chưa xác minh)")).toBeVisible();
  await notice.getByRole("button", { name: "Gửi lại email xác minh" }).click();
  await expect(notice.getByRole("status")).toHaveText("Đã gửi. Hãy kiểm tra hộp thư, cả mục thư rác.");
  await expect(notice.getByRole("button", { name: "Gửi lại email xác minh" })).toBeDisabled();
  expect(api.find("POST", "/users/me/email-verification")[0].body).toEqual({ locale: "vi" });
});

test("V2 the link verifies the email, drops the token from the address and refreshes the session", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, user: UNVERIFIED });
  await page.goto(`/verify-email#token=${TOKEN}`);
  await expect(page.getByText("Email đã được xác minh. Giờ bạn có thể đặt hàng.")).toBeVisible({ timeout: 30_000 });
  expect(api.find("POST", "/auth/email/verify")[0].body).toEqual({ token: TOKEN });
  expect(new URL(page.url()).hash).toBe("");
  await page.getByRole("link", { name: "Về trang tài khoản" }).click();
  await expect(page.getByText("(Đã xác minh)")).toBeVisible();
  await expect(page.getByRole("region", { name: "Email chưa được xác minh" })).toHaveCount(0);
});

test("V3 a dead link and a missing token say what to do", async ({ page, context }) => {
  await installApi(context, { hasSession: false, verify: () => apiError(400, "VERIFY_LINK_INVALID") });
  await page.goto(`/verify-email#token=${TOKEN}`);
  await expect(page.getByText("Link không hợp lệ, đã dùng hoặc đã hết hạn.", { exact: false })).toBeVisible({ timeout: 30_000 });
  await page.goto("/verify-email");
  await expect(page.getByText("Không tìm thấy link xác minh", { exact: false })).toBeVisible();
});
