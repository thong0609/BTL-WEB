import assert from "node:assert/strict";
import { test } from "node:test";
import { chatLinks } from "../src/lib/chat";

test("chat links come from the configured ids, and odd values are ignored", () => {
  assert.deepEqual(chatLinks({ ZALO_CHAT: "0900 000 001", MESSENGER_PAGE: " commerce.demo " }), { zalo: "https://zalo.me/0900000001", messenger: "https://m.me/commerce.demo" });
  assert.deepEqual(chatLinks({}), { zalo: null, messenger: null });
  for (const [zalo, page] of [["https://evil.test", "a/b?c"], ["09", "abc"], ["0900000001x", "evil.test/x"]]) {
    assert.deepEqual(chatLinks({ ZALO_CHAT: zalo, MESSENGER_PAGE: page }), { zalo: null, messenger: null });
  }
});
