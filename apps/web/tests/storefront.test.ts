import assert from "node:assert/strict";
import { test } from "node:test";
import { getAdminToken, setAccessTokenSource } from "../src/lib/auth/admin-token";
import { MESSAGES } from "../src/i18n/messages";
import { availabilityLabel, categoryKind } from "../src/lib/site";

test("category illustrations follow the category slug", () => {
  assert.equal(categoryKind("chuot-may-tinh"), "mouse");
  assert.equal(categoryKind("ban-phim"), "keyboard");
  assert.equal(categoryKind("tai-nghe"), "headphones");
  assert.equal(categoryKind("man-hinh"), "monitor");
  assert.equal(categoryKind("luu-tru"), "storage");
  assert.equal(categoryKind("phu-kien-laptop"), "laptop");
  assert.equal(categoryKind(undefined), "box");
  assert.equal(categoryKind("do-choi"), "box");
});

test("availability is shown in words, never as an enum", () => {
  const words = (value: string, locale: "vi" | "en") => MESSAGES[locale].availability[availabilityLabel(value).key];
  assert.equal(words("IN_STOCK", "vi"), "Còn hàng");
  assert.equal(words("OUT_OF_STOCK", "vi"), "Hết hàng");
  assert.equal(words("UNKNOWN", "vi"), "Liên hệ");
  assert.equal(words("OUT_OF_STOCK", "en"), "Out of stock");
  assert.equal(availabilityLabel("IN_STOCK").tone, "ok");
});

test("admin pages get the session token, waiting for the provider to register", async () => {
  const pending = getAdminToken(1_000);
  const unregister = setAccessTokenSource(async () => "session-token");
  assert.equal(await pending, "session-token");
  unregister();
  assert.equal(await getAdminToken(10), "");
});

test("a signed-out or failing session gives no token", async () => {
  const signedOut = setAccessTokenSource(async () => null);
  assert.equal(await getAdminToken(), "");
  signedOut();
  const failing = setAccessTokenSource(async () => { throw new Error("network"); });
  assert.equal(await getAdminToken(), "");
  failing();
});
