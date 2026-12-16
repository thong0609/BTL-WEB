import { defineConfig } from "@playwright/test";

// API responses are intercepted by these UI tests; no shared database/broker is used.
export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  retries: 0,
  reporter: "list",
  // Vietnamese browsers, as the specs read Vietnamese text; language.spec.ts sets its own.
  use: { baseURL: "http://127.0.0.1:3191", locale: "vi-VN", trace: "retain-on-failure", screenshot: "only-on-failure" },
  webServer: [
    // What the Next server itself reads while rendering (tests/browser/seo.spec.ts).
    { command: "node tests/browser/seo-gateway.mjs", port: 3192, reuseExistingServer: false },
    {
      command: "node node_modules/next/dist/bin/next dev --webpack --hostname 127.0.0.1 --port 3191",
      url: "http://127.0.0.1:3191",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { GATEWAY_URL: "http://127.0.0.1:3192", SITE_URL: "https://shop.example.test", ZALO_CHAT: "0900000001", MESSENGER_PAGE: "commerce.demo", NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
