import { expect, test } from "@playwright/test";
import { USER, installApi, waitForHydration } from "./auth-harness";

// Shop policies and consent to them (DEC-35).

test("P1 the footer leads to every policy, and a policy page links to the others", async ({ page, context }) => {
  await installApi(context, { hasSession: false });
  await page.goto("/");
  const footer = page.getByRole("contentinfo");
  for (const name of ["Điều khoản sử dụng", "Chính sách bảo mật", "Chính sách đổi trả", "Chính sách giao hàng"]) {
    await expect(footer.getByRole("link", { name })).toBeVisible();
  }
  await footer.getByRole("link", { name: "Chính sách bảo mật" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Chính sách bảo mật" })).toBeVisible();
  await expect(page.getByText("Nghị định 13/2023/NĐ-CP", { exact: false })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Chính sách cửa hàng" });
  await expect(nav.getByRole("link", { name: "Chính sách bảo mật" })).toHaveAttribute("aria-current", "page");
  await nav.getByRole("link", { name: "Chính sách giao hàng" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Chính sách giao hàng" })).toBeVisible();
});

test("P2 an unknown policy is a 404", async ({ page }) => {
  const response = await page.goto("/policies/unknown");
  expect(response?.status()).toBe(404);
});

test("P3 an account that never agreed is asked on the Account page, once", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, user: { ...USER, privacyPolicyVersion: null } as typeof USER });
  await context.route("**/api/v1/users/me/privacy-consent", (route) => route.fulfill({ status: 204, headers: { "Cache-Control": "no-store" } }));
  await page.goto("/account");
  await waitForHydration(page, api);
  const notice = page.getByRole("region", { name: "Đồng ý với chính sách của cửa hàng" });
  await expect(notice).toBeVisible({ timeout: 30_000 });
  const sent = page.waitForRequest("**/api/v1/users/me/privacy-consent");
  await notice.getByRole("button", { name: "Tôi đồng ý" }).click();
  expect((await sent).postDataJSON()).toEqual({ policyVersion: "2026-12-16" });
  await expect(notice).toHaveCount(0);
});
