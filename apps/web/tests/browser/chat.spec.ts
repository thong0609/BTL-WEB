import { expect, test } from "@playwright/test";
import { installApi, waitForHydration } from "./auth-harness";

// Chat buttons (DEC-34). playwright.config.ts sets ZALO_CHAT and MESSENGER_PAGE for the server.

test("C1 the chat button opens Zalo and Messenger links in a new tab, and Escape closes it", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: false });
  await page.goto("/track");
  await waitForHydration(page, api);
  const chat = page.getByRole("complementary", { name: "Chat với cửa hàng" });
  const toggle = chat.getByRole("button");
  await expect(toggle).toHaveText("Chat với cửa hàng");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(toggle).toHaveText("Đóng");
  const zalo = chat.getByRole("link", { name: "Chat qua Zalo" });
  await expect(zalo).toHaveAttribute("href", "https://zalo.me/0900000001");
  await expect(zalo).toHaveAttribute("target", "_blank");
  await expect(zalo).toHaveAttribute("rel", "noopener noreferrer");
  await expect(chat.getByRole("link", { name: "Chat qua Messenger" })).toHaveAttribute("href", "https://m.me/commerce.demo");
  await page.keyboard.press("Escape");
  await expect(chat.getByRole("link")).toHaveCount(0);
});

test("C2 the admin area has no chat button", async ({ page, context }) => {
  await installApi(context, { hasSession: false });
  await page.goto("/admin");
  await expect(page.getByRole("complementary", { name: "Chat với cửa hàng" })).toHaveCount(0);
});
