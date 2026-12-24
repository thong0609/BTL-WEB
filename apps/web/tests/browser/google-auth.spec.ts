import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import {
  GOOGLE_CODES,
  OTHER_ORIGIN,
  STUB_PATH,
  TEXT,
  USER,
  apiError,
  installApi,
  waitForHydration,
  type Api,
} from "./auth-harness";

// What this file covers: the browser side of "Continue with Google" and account linking, against
// stubs. It does NOT prove anything about Google, COOP, a real popup, or the Set-Cookie headers
// of Identity or the Gateway. Texts are copied from the handover document (4.8), not from src.

const GOOGLE_BUTTON = { name: "Tiếp tục với Google", exact: true } as const;

async function openLogin(page: Page, api: Api, query = "") {
  await page.goto(`/login${query}`);
  await waitForHydration(page, api);
}

async function openAccount(page: Page, api: Api) {
  await page.goto("/account");
  await waitForHydration(page, api);
  await expect(page.getByRole("heading", { name: "Phương thức đăng nhập" })).toBeVisible();
}

async function startLinking(page: Page, password = "test-only-password") {
  await page.getByRole("button", { name: "Liên kết Google", exact: true }).click();
  await page.getByLabel("Nhập mật khẩu để liên kết Google").fill(password);
  await page.getByRole("button", GOOGLE_BUTTON).click();
}

/** Opens the app's own popup (held open by the stub) and returns it. */
async function openHeldPopup(page: Page, api: Api) {
  api.popup = { mode: "hold" };
  const opened = page.waitForEvent("popup");
  await page.getByRole("button", GOOGLE_BUTTON).click();
  const popup = await opened;
  await expect(popup).toHaveTitle("google stub");
  await expect(page.getByRole("button", { name: "Đang chờ Google..." })).toBeVisible();
  return popup;
}

/** The real popup reports success (same origin, source = the popup window). */
async function finishFromPopup(popup: Page, data: unknown) {
  await popup.evaluate((body) => window.opener.postMessage(body, window.location.origin), data);
}

test("G0 popup success through both channels signs in and runs one session check", async ({ page, context }) => {
  const api = await installApi(context);
  await openLogin(page, api);
  const opened = page.waitForEvent("popup");
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await opened;
  await expect(page).toHaveURL("/");
  // One check at page load, exactly one more for the popup result (two channels, one outcome).
  expect(api.count("POST", "/auth/refresh")).toBe(2);
  const [start] = api.find("GET", "/auth/google/start");
  expect(api.find("GET", "/auth/google/start")).toHaveLength(1);
  expect(start.query.get("intent")).toBe("login");
  expect(start.query.get("display")).toBe("popup");
});

// ---------------------------------------------------------------------------------------------
// G1: popup blocked
// ---------------------------------------------------------------------------------------------

async function blockPopups(context: BrowserContext) {
  await context.addInitScript(() => {
    window.open = () => null;
  });
}

test("G1a blocked popup on login: whole page goes to display=redirect, `next` is lost", async ({ page, context }) => {
  const api = await installApi(context, { redirectTo: "/login?google=success" });
  await blockPopups(context);
  let popups = 0;
  page.on("popup", () => popups++);
  await openLogin(page, api, "?next=%2Faccount");
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page).toHaveURL("/");
  expect(popups).toBe(0);
  const starts = api.find("GET", "/auth/google/start");
  expect(starts).toHaveLength(1);
  expect(starts[0].query.get("intent")).toBe("login");
  expect(starts[0].query.get("display")).toBe("redirect");
  test.info().annotations.push({ type: "observation", description: "next=/account was dropped; user landed on / (known limitation)" });
});

test("G1b blocked popup, redirect comes back with an error: text shown and the address bar is cleaned", async ({ page, context }) => {
  const api = await installApi(context, { redirectTo: "/login?google=error&code=GOOGLE_AUTH_FAILED", serverCompletesGoogle: false });
  await blockPopups(context);
  await openLogin(page, api);
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page.getByText(TEXT.GOOGLE_AUTH_FAILED)).toBeVisible();
  await expect(page).toHaveURL("/login");
});

test("G1c blocked popup while linking: instructions are shown, no redirect, nothing sent to the server", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  await blockPopups(context);
  await openAccount(page, api);
  await startLinking(page);
  await expect(page.getByText(TEXT.blocked)).toBeVisible();
  await expect(page).toHaveURL("/account");
  expect(api.count("POST", "/auth/google/link/begin")).toBe(0);
  expect(api.count("GET", "/auth/google/start")).toBe(0);
});

// ---------------------------------------------------------------------------------------------
// G2: popup closed without a message
// ---------------------------------------------------------------------------------------------

test("G2a login: popup vanishes but the server has a session -> treated as signed in, one session check", async ({ page, context }) => {
  const api = await installApi(context, { popup: { mode: "close", afterMs: 300 }, serverCompletesGoogle: true });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByText(TEXT.cancelled)).toHaveCount(0);
  expect(api.count("POST", "/auth/refresh")).toBe(before + 1);
});

test("G2b login: popup closed, no session -> waits ~1.5 s, then the cancelled text; one session check", async ({ page, context }) => {
  const api = await installApi(context, { popup: { mode: "close", afterMs: 300 }, serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const opened = page.waitForEvent("popup");
  await page.getByRole("button", GOOGLE_BUTTON).click();
  const popup = await opened;
  if (!popup.isClosed()) await popup.waitForEvent("close");
  await page.waitForTimeout(1000);
  await expect(page.getByText(TEXT.cancelled)).toHaveCount(0); // still inside the 1.5 s grace
  await expect(page.getByText(TEXT.cancelled)).toBeVisible({ timeout: 4000 });
  await page.waitForTimeout(700);
  expect(api.count("POST", "/auth/refresh")).toBe(before + 1);
  await expect(page).toHaveURL("/login");
  await expect(page.getByRole("button", GOOGLE_BUTTON)).toBeEnabled();
});

test("G2c login: popup closed and the session check itself fails (503) -> cancelled text, no false 'could not check' notice", async ({ page, context }) => {
  const api = await installApi(context, {
    popup: { mode: "close", afterMs: 300 },
    serverCompletesGoogle: false,
    refresh: (n) => (n === 1 ? apiError(401, "AUTH_INVALID") : apiError(503, "DEPENDENCY_UNAVAILABLE")),
  });
  await openLogin(page, api);
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page.getByText(TEXT.cancelled)).toBeVisible({ timeout: 6000 });
  expect(api.count("POST", "/auth/refresh")).toBe(2);
  await expect(page.getByText("Không kiểm tra được phiên đăng nhập hiện tại.")).toHaveCount(0);
});

test("G2d link: popup vanishes but Google is already linked on the server -> 'Đã liên kết', identities read once more", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, popup: { mode: "close", afterMs: 300 }, serverCompletesGoogle: true });
  await openAccount(page, api);
  await expect(page.getByRole("button", { name: "Liên kết Google", exact: true })).toBeVisible();
  const before = api.count("GET", "/users/me/identities"); // dev mode may read it twice on mount
  await startLinking(page);
  await expect(page.getByText(TEXT.linked)).toBeVisible({ timeout: 6000 });
  await expect(page.getByText(TEXT.cancelled)).toHaveCount(0);
  expect(api.count("GET", "/users/me/identities")).toBe(before + 1);
});

test("G2e link: popup closed, not linked on the server -> cancelled text, identities read once more", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, popup: { mode: "close", afterMs: 300 }, serverCompletesGoogle: false });
  await openAccount(page, api);
  await expect(page.getByRole("button", { name: "Liên kết Google", exact: true })).toBeVisible();
  const before = api.count("GET", "/users/me/identities"); // dev mode may read it twice on mount
  await startLinking(page);
  await expect(page.getByText(TEXT.cancelled)).toBeVisible({ timeout: 6000 });
  await expect(page.getByText(TEXT.linked)).toHaveCount(0);
  expect(api.count("GET", "/users/me/identities")).toBe(before + 1);
});

// ---------------------------------------------------------------------------------------------
// G3: every error code has its exact text, on every way a result can arrive
// ---------------------------------------------------------------------------------------------

for (const code of GOOGLE_CODES) {
  test(`G3 ${code} through the popup on /login`, async ({ page, context }) => {
    const api = await installApi(context, { popup: { mode: "error", code }, serverCompletesGoogle: false });
    await openLogin(page, api);
    await page.getByRole("button", GOOGLE_BUTTON).click();
    await expect(page.getByText(TEXT[code], { exact: true })).toBeVisible();
    await expect(page).toHaveURL("/login");
    expect(api.count("POST", "/auth/refresh")).toBe(1); // an error result asks nothing more of the server
  });

  test(`G3 ${code} through the redirect (?google=error&code=...) on /login`, async ({ page, context }) => {
    const api = await installApi(context);
    await page.goto(`/login?google=error&code=${code}`);
    await waitForHydration(page, api);
    await expect(page.getByText(TEXT[code], { exact: true })).toBeVisible();
    await expect(page).toHaveURL("/login");
  });

  test(`G3 ${code} through the popup while linking on /account`, async ({ page, context }) => {
    const api = await installApi(context, { hasSession: true, popup: { mode: "error", code }, serverCompletesGoogle: false });
    await openAccount(page, api);
    await startLinking(page);
    await expect(page.getByText(TEXT[code], { exact: true })).toBeVisible();
    await expect(page.getByText(TEXT.linked)).toHaveCount(0);
  });
}

// ---------------------------------------------------------------------------------------------
// G4: who may speak
// ---------------------------------------------------------------------------------------------

async function expectStillWaiting(page: Page, api: Api, refreshesBefore: number) {
  await page.waitForTimeout(700);
  await expect(page.getByRole("button", { name: "Đang chờ Google..." })).toBeVisible();
  await expect(page).toHaveURL("/login");
  expect(api.count("POST", "/auth/refresh")).toBe(refreshesBefore);
}

async function thenRealPopupFinishes(page: Page, api: Api, popup: Page) {
  api.hasSession = true;
  await finishFromPopup(popup, { type: "google-auth", status: "success" });
  await expect(page).toHaveURL("/");
}

test("G4a a message from another ORIGIN is ignored; the real popup still works afterwards", async ({ page, context }) => {
  const api = await installApi(context, { serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const popup = await openHeldPopup(page, api);
  const other = context.waitForEvent("page");
  await page.evaluate((url) => {
    window.open(url, "_blank");
  }, `${OTHER_ORIGIN}${STUB_PATH}?mode=attack`);
  const attacker = await other;
  await attacker.waitForLoadState();
  expect(new URL(attacker.url()).origin).toBe(OTHER_ORIGIN);
  await expectStillWaiting(page, api, before);
  await thenRealPopupFinishes(page, api, popup);
});

test("G4g the REAL popup, after navigating to another origin, cannot report a result (origin check on its own)", async ({ page, context }) => {
  const api = await installApi(context, { serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const popup = await openHeldPopup(page, api);
  // Same window object as the app opened (so `event.source` matches), but now on another origin.
  // The window navigates itself (as a Google redirect would); popup.goto() would cut window.opener.
  await popup.evaluate((url) => {
    window.location.href = url;
  }, `${OTHER_ORIGIN}${STUB_PATH}?mode=attack`);
  await popup.waitForURL((url) => url.origin === OTHER_ORIGIN);
  await expect(popup).toHaveTitle("google stub");
  await expectStillWaiting(page, api, before);
  // Back on this origin the same window is believed again.
  api.hasSession = true;
  await popup.evaluate((url) => {
    window.location.href = url;
  }, `${new URL(page.url()).origin}${STUB_PATH}?mode=success`);
  await expect(page).toHaveURL("/");
});

test("G4b a same-origin message that is NOT from the popup (another window) is ignored", async ({ page, context }) => {
  const api = await installApi(context, { serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const popup = await openHeldPopup(page, api);
  const other = context.waitForEvent("page");
  await page.evaluate((url) => {
    window.open(url, "_blank");
  }, `${STUB_PATH}?mode=attack`);
  const attacker = await other;
  await attacker.waitForLoadState();
  expect(new URL(attacker.url()).origin).toBe(new URL(page.url()).origin);
  await expectStillWaiting(page, api, before);
  await thenRealPopupFinishes(page, api, popup);
});

test("G4c a same-origin message from the app window itself is ignored", async ({ page, context }) => {
  const api = await installApi(context, { serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const popup = await openHeldPopup(page, api);
  await page.evaluate(() => window.postMessage({ type: "google-auth", status: "success" }, window.location.origin));
  await expectStillWaiting(page, api, before);
  await thenRealPopupFinishes(page, api, popup);
});

test("G4d malformed messages from the real popup are ignored (extra key, unknown code, code on success, wrong type)", async ({ page, context }) => {
  const api = await installApi(context, { serverCompletesGoogle: false });
  await openLogin(page, api);
  const before = api.count("POST", "/auth/refresh");
  const popup = await openHeldPopup(page, api);
  for (const body of [
    { type: "google-auth", status: "success", extra: 1 },
    { type: "google-auth", status: "error", code: "NOT_A_REAL_CODE" },
    { type: "google-auth", status: "success", code: "GOOGLE_AUTH_FAILED" },
    { type: "other", status: "success" },
    "google-auth",
  ]) {
    await finishFromPopup(popup, body);
  }
  await expectStillWaiting(page, api, before);
  await thenRealPopupFinishes(page, api, popup);
});

test("G4e two channels disagree: the first answer counts, the second is dropped", async ({ page, context }) => {
  const api = await installApi(context, { popup: { mode: "conflict" }, serverCompletesGoogle: false });
  await openLogin(page, api);
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page.getByText(TEXT.GOOGLE_AUTH_FAILED, { exact: true })).toBeVisible();
  await page.waitForTimeout(700);
  await expect(page).toHaveURL("/login"); // the later BroadcastChannel "success" did not sign anyone in
  expect(api.count("POST", "/auth/refresh")).toBe(1);
});

test("G4f popup answers only through BroadcastChannel (window.opener unusable): still accepted once", async ({ page, context }) => {
  const api = await installApi(context, { popup: { mode: "success", via: "bc" } });
  await openLogin(page, api);
  await page.getByRole("button", GOOGLE_BUTTON).click();
  await expect(page).toHaveURL("/");
  expect(api.count("POST", "/auth/refresh")).toBe(2);
});

// ---------------------------------------------------------------------------------------------
// G5: /account linking
// ---------------------------------------------------------------------------------------------

test("G5a account WITHOUT a password but with Google: methods are shown, there is no link button", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, identities: { hasPassword: false, google: "gmail-test@example.test" } });
  await openAccount(page, api);
  await expect(page.getByText("Chưa đặt", { exact: true })).toBeVisible();
  await expect(page.getByText("Đã liên kết (gmail-test@example.test)", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Liên kết Google", exact: true })).toHaveCount(0);
  test.info().annotations.push({ type: "observation", description: "no password + Google linked: no link control, no set-password control" });
});

test("G5b account with neither password nor Google (not reachable in the MVP): no link button either", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, identities: { hasPassword: false, google: null } });
  await openAccount(page, api);
  await expect(page.getByText("Chưa liên kết", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Liên kết Google", exact: true })).toHaveCount(0);
  test.info().annotations.push({ type: "observation", description: "no password + no Google: the user sees status only, no way to act" });
});

test("G5c link succeeds: password goes to link/begin, then 'Đã liên kết tài khoản Google.' and the row updates", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, popup: { mode: "success" }, serverCompletesGoogle: true });
  await openAccount(page, api);
  await expect(page.getByText("Chưa liên kết", { exact: true })).toBeVisible();
  await startLinking(page, "correct horse battery");
  await expect(page.getByText(TEXT.linked)).toBeVisible();
  await expect(page.getByText("Đã liên kết (gmail-test@example.test)", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Liên kết Google", exact: true })).toHaveCount(0);
  const begin = api.find("POST", "/auth/google/link/begin");
  expect(begin).toHaveLength(1);
  expect(begin[0].body).toEqual({ password: "correct horse battery" });
  expect(begin[0].headers["authorization"]).toBe("Bearer only-ui-test");
  const [start] = api.find("GET", "/auth/google/start");
  expect(start.query.get("intent")).toBe("link");
  expect(start.query.get("display")).toBe("popup");
});

test("G5d wrong password: 'Mật khẩu không đúng.', the Google popup is closed and never started", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true, linkBegin: () => apiError(403, "REAUTH_FAILED") });
  await openAccount(page, api);
  const opened = page.waitForEvent("popup");
  await startLinking(page);
  const popup = await opened;
  await expect(page.getByText(TEXT.wrongPassword)).toBeVisible();
  if (!popup.isClosed()) await popup.waitForEvent("close");
  expect(api.count("GET", "/auth/google/start")).toBe(0);
  await expect(page.getByRole("main").getByRole("region", { name: "Thông tin cá nhân" }).getByText(USER.fullName)).toBeVisible();
});

test("G5e link/begin 429: the wait is explained, the popup is closed and Google is never started", async ({ page, context }) => {
  const api = await installApi(context, {
    hasSession: true,
    linkBegin: () => ({
      status: 429,
      json: { code: "RATE_LIMITED", message: "Too many requests", requestId: "ui-test-request", details: { retryAfterSeconds: 900 } },
    }),
  });
  await openAccount(page, api);
  const opened = page.waitForEvent("popup");
  await startLinking(page);
  const popup = await opened;
  await expect(page.getByText("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 15 phút.", { exact: true })).toBeVisible();
  await expect(page.getByText("Too many requests")).toHaveCount(0);
  if (!popup.isClosed()) await popup.waitForEvent("close");
  expect(api.count("GET", "/auth/google/start")).toBe(0);
  expect(api.count("POST", "/auth/google/link/begin")).toBe(1);
});
