import { expect, test, type Page } from "@playwright/test";
import { USER, apiError, fillLogin, installApi, token, waitForHydration, type Api } from "./auth-harness";

// Browser behaviour of the email/password pages and of the session checks, against stubs.
// There is no Identity or Gateway behind these tests: nothing here says how the real backend
// answers, and R1/R2 only describe what the FRONTEND does with a stub that answers on request.

const LOGIN_BUTTON = { name: "Đăng nhập", exact: true } as const;
const REGISTER_BUTTON = { name: "Đăng ký", exact: true } as const;
const RESTORE_NOTICE = "Không kiểm tra được phiên đăng nhập hiện tại.";

const LOGIN_REJECTED = "Email hoặc mật khẩu không đúng.";
const ACCOUNT_DISABLED = "Tài khoản này đã bị khóa. Vui lòng liên hệ quản trị viên.";
const UNREACHABLE = "Không kết nối được máy chủ. Vui lòng thử lại sau.";

async function openLogin(page: Page, api: Api, query = "") {
  await page.goto(`/login${query}`);
  await waitForHydration(page, api);
}

async function openRegister(page: Page, api: Api) {
  await page.goto("/register");
  await waitForHydration(page, api);
}

/** Visible alerts of the app. The framework's own empty route announcer is not an alert shown to people. */
async function appAlerts(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll('[role="alert"]'))
      .filter((el) => el.id !== "__next-route-announcer__" && (el.textContent ?? "").trim() !== "")
      .map((el) => (el.textContent ?? "").trim().replace(/\s+/g, " ")),
  );
}

// ---------------------------------------------------------------------------------------------
// A1: login error texts
// ---------------------------------------------------------------------------------------------

for (const [status, code, text, label] of [
  [403, "FORBIDDEN", ACCOUNT_DISABLED, "403 (account disabled)"],
  [401, "AUTH_INVALID", LOGIN_REJECTED, "401 (wrong credentials)"],
  [400, "VALIDATION_ERROR", LOGIN_REJECTED, "400 (rejected input)"],
  [503, "DEPENDENCY_UNAVAILABLE", UNREACHABLE, "503 (service down)"],
] as const) {
  test(`A1 login ${label} shows its own text`, async ({ page, context }) => {
    const api = await installApi(context, { login: () => apiError(status, code) });
    await openLogin(page, api);
    await fillLogin(page);
    await page.getByRole("button", LOGIN_BUTTON).click();
    await expect(page.getByText(text, { exact: true })).toBeVisible();
    await expect(page).toHaveURL("/login");
    for (const other of [ACCOUNT_DISABLED, LOGIN_REJECTED, UNREACHABLE].filter((t) => t !== text)) {
      await expect(page.getByText(other, { exact: true })).toHaveCount(0);
    }
    expect(api.count("POST", "/auth/login")).toBe(1);
  });
}

// ---------------------------------------------------------------------------------------------
// A2: accessibility and recovery
// ---------------------------------------------------------------------------------------------

test("A2a login: a validation error moves focus to the first field with an error", async ({ page, context }) => {
  const api = await installApi(context);
  await openLogin(page, api);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page.locator("#login-email")).toBeFocused();
  await page.getByLabel("Email", { exact: true }).fill(USER.email);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page.locator("#login-password")).toBeFocused();
  expect(api.count("POST", "/auth/login")).toBe(0);
});

test("A2b register: focus goes to the first field with an error, in page order", async ({ page, context }) => {
  const api = await installApi(context);
  await openRegister(page, api);
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.locator("#register-full-name")).toBeFocused();
  await page.getByLabel("Họ và tên", { exact: true }).fill("Nguyễn Văn A");
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.locator("#register-email")).toBeFocused();
  await page.getByLabel("Email", { exact: true }).fill(USER.email);
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.locator("#register-password")).toBeFocused();
  await page.getByLabel("Mật khẩu", { exact: true }).fill("mat-khau-du-dai-1");
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.locator("#register-confirm-password")).toBeFocused();
  // Every field is right but the policies are not agreed to (DEC-35): still nothing is sent.
  await page.getByLabel("Nhập lại mật khẩu", { exact: true }).fill("mat-khau-du-dai-1");
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.locator("#register-consent")).toBeFocused();
  await expect(page.getByText("Bạn cần đồng ý để tạo tài khoản.")).toBeVisible();
  expect(api.count("POST", "/auth/register")).toBe(0);
  await page.locator("#register-consent").check();
  await expect(page.getByText("Bạn cần đồng ý để tạo tài khoản.")).toHaveCount(0);
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect.poll(() => api.count("POST", "/auth/register")).toBe(1);
  expect(api.find("POST", "/auth/register")[0].body).toMatchObject({ acceptedPolicyVersion: "2026-12-16", locale: "vi" });
});

test("A2c /login: when the session check fails (503) there is a 'Thử lại' button, and it asks again", async ({ page, context }) => {
  const api = await installApi(context, {
    refresh: (n) => (n <= 2 ? apiError(503, "DEPENDENCY_UNAVAILABLE") : apiError(401, "AUTH_INVALID")),
  });
  await openLogin(page, api);
  const notice = page.getByText(RESTORE_NOTICE);
  await expect(notice).toBeVisible();
  const retry = page.getByRole("button", { name: "Thử lại", exact: true });
  await expect(retry).toBeVisible();
  const before = api.count("POST", "/auth/refresh");
  await retry.click();
  await expect.poll(() => api.count("POST", "/auth/refresh")).toBe(before + 1);
  await expect(notice).toBeVisible(); // second answer was 503 again
  await retry.click();
  await expect.poll(() => api.count("POST", "/auth/refresh")).toBe(before + 2);
  await expect(notice).toHaveCount(0); // third answer: no session, no failure
  await expect(page).toHaveURL("/login");
});

test("A2d the 'could not check the session' notice is gone once a login has succeeded", async ({ page, context }) => {
  const api = await installApi(context, {
    refresh: (n) => (n === 1 ? apiError(503, "DEPENDENCY_UNAVAILABLE") : api.hasSession ? { status: 200, json: token() } : apiError(401, "AUTH_INVALID")),
  });
  await openLogin(page, api);
  await expect(page.getByText(RESTORE_NOTICE)).toBeVisible();
  await page.evaluate(() => {
    (window as unknown as { __noReload: number }).__noReload = 1; // lost on a full page load
  });
  await fillLogin(page);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page).toHaveURL("/");
  // Client-side only: go to the account page, sign out there, and arrive back on /login.
  await page.evaluate(() => (window as unknown as { next: { router: { push(url: string): void } } }).next.router.push("/account"));
  await expect(page.getByRole("heading", { name: "Tài khoản của tôi" })).toBeVisible();
  await page.getByRole("main").getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
  await expect(page.getByRole("heading", { name: "Đăng nhập" })).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { __noReload?: number }).__noReload)).toBe(1);
  await expect(page.getByText(RESTORE_NOTICE)).toHaveCount(0);
});

test("A2e every text input on /login and /register has a computed font-size of at least 16px", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: false });
  const sizes: Record<string, number[]> = {};
  const read = (selector = 'main input:not([type="checkbox"])') =>
    page.evaluate((s) => Array.from(document.querySelectorAll(s)).map((el) => parseFloat(getComputedStyle(el).fontSize)), selector);
  await openLogin(page, api);
  sizes.login = await read();
  await openRegister(page, api);
  sizes.register = await read();
  expect(sizes.login.length).toBe(2);
  expect(sizes.register.length).toBe(4);
  for (const [name, list] of Object.entries(sizes)) {
    for (const size of list) expect(size, `${name} input font-size`).toBeGreaterThanOrEqual(16);
  }
  test.info().annotations.push({ type: "font-size", description: JSON.stringify(sizes) });
});

test("A2f the link-password input on /account is at least 16px too", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: true });
  await page.goto("/account");
  await waitForHydration(page, api);
  await page.getByRole("button", { name: "Liên kết Google", exact: true }).click();
  const size = await page.locator("#link-password").evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  expect(size).toBeGreaterThanOrEqual(16);
});

test("A2g number of role=alert elements shown together on /login (recorded)", async ({ page, context }) => {
  const api = await installApi(context, {
    refresh: () => apiError(503, "DEPENDENCY_UNAVAILABLE"),
    login: () => apiError(401, "AUTH_INVALID"),
    popup: { mode: "error", code: "GOOGLE_AUTH_FAILED" },
    serverCompletesGoogle: false,
  });
  const seen: { state: string; count: number; texts: string[] }[] = [];
  const record = async (state: string) => {
    const texts = await appAlerts(page);
    seen.push({ state, count: texts.length, texts });
  };
  await page.goto("/login?google=error&code=GOOGLE_AUTH_FAILED");
  await waitForHydration(page, api);
  await expect(page.getByText(RESTORE_NOTICE)).toBeVisible();
  await record("1 landing error + session check failed");
  await page.getByRole("button", LOGIN_BUTTON).click(); // empty submit: two field errors
  await expect(page.locator("#login-email-error")).toBeVisible();
  await record("2 two field errors + session check failed");
  await page.getByRole("button", { name: "Tiếp tục với Google", exact: true }).click();
  await expect(page.getByText("Đăng nhập Google không thành công. Vui lòng thử lại.", { exact: true })).toBeVisible();
  await record("3 field errors + Google error + session check failed");
  await fillLogin(page);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page.getByText(LOGIN_REJECTED, { exact: true })).toBeVisible();
  await record("4 wrong password + Google error + session check failed");
  const max = Math.max(...seen.map((s) => s.count));
  test.info().annotations.push({ type: "alert-count", description: JSON.stringify({ max, seen }) });
  console.log(`A2g alerts: ${JSON.stringify(seen.map((s) => [s.state, s.count]))} max=${max}`);
  expect(max).toBeGreaterThan(0);
});

// ---------------------------------------------------------------------------------------------
// A3: double submit
// ---------------------------------------------------------------------------------------------

test("A3a login: two clicks in the same tick send one POST /auth/login", async ({ page, context }) => {
  const api = await installApi(context, { login: () => ({ status: 200, json: token(), delayMs: 400 }) });
  await openLogin(page, api);
  await fillLogin(page);
  await page.getByRole("button", LOGIN_BUTTON).evaluate((button) => {
    if (button instanceof HTMLButtonElement) {
      button.click();
      button.click();
    }
  });
  await page.waitForTimeout(1200);
  expect(api.count("POST", "/auth/login")).toBe(1);
});

test("A3b login: submitting over and over right after success still sends one POST", async ({ page, context }) => {
  const api = await installApi(context, { login: () => ({ status: 200, json: token() }) });
  await openLogin(page, api);
  await fillLogin(page);
  await page.evaluate(async () => {
    const form = document.querySelector("main form");
    if (!(form instanceof HTMLFormElement)) throw new Error("no form");
    const until = Date.now() + 700;
    while (Date.now() < until && form.isConnected) {
      form.requestSubmit();
      await new Promise((resolve) => setTimeout(resolve, 5));
    }
  });
  await page.waitForTimeout(500);
  expect(api.count("POST", "/auth/login")).toBe(1);
});

test("A3c login: a failed attempt can be retried (the lock is released on failure)", async ({ page, context }) => {
  const api = await installApi(context, { login: (n) => (n === 1 ? apiError(401, "AUTH_INVALID") : { status: 200, json: token() }) });
  await openLogin(page, api);
  await fillLogin(page);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page.getByText(LOGIN_REJECTED, { exact: true })).toBeVisible();
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page).toHaveURL("/");
  expect(api.count("POST", "/auth/login")).toBe(2);
});

async function fillRegister(page: Page) {
  await page.getByLabel("Họ và tên", { exact: true }).fill("Nguyễn Văn A");
  await page.getByLabel("Email", { exact: true }).fill(USER.email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("mat-khau-du-dai-1");
  await page.getByLabel("Nhập lại mật khẩu", { exact: true }).fill("mat-khau-du-dai-1");
  await page.locator("#register-consent").check();
}

test("A3d register: two clicks in the same tick send one POST /auth/register", async ({ page, context }) => {
  const api = await installApi(context, { register: () => ({ status: 201, json: USER, delayMs: 400 }) });
  await openRegister(page, api);
  await fillRegister(page);
  await page.getByRole("button", REGISTER_BUTTON).evaluate((button) => {
    if (button instanceof HTMLButtonElement) {
      button.click();
      button.click();
    }
  });
  await expect(page).toHaveURL(/\/login\?registered=1$/);
  expect(api.count("POST", "/auth/register")).toBe(1);
});

test("A3e register: a failed attempt (409) can be retried", async ({ page, context }) => {
  const api = await installApi(context, { register: (n) => (n === 1 ? apiError(409, "CONFLICT") : { status: 201, json: USER }) });
  await openRegister(page, api);
  await fillRegister(page);
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.getByText("Email này đã được đăng ký.", { exact: true })).toBeVisible();
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page).toHaveURL(/\/login\?registered=1$/);
  expect(api.count("POST", "/auth/register")).toBe(2);
});

test("A3f login and register: too many attempts (429) say how long to wait", async ({ page, context }) => {
  const limited = (seconds: number) => ({ status: 429, headers: { "Retry-After": String(seconds) }, json: { code: "RATE_LIMITED", message: "Too many requests", requestId: "ui-test-request", details: { retryAfterSeconds: seconds } } });
  const api = await installApi(context, { login: () => limited(840), register: () => limited(3600) });
  await openLogin(page, api);
  await fillLogin(page);
  await page.getByRole("button", LOGIN_BUTTON).click();
  await expect(page.getByRole("alert").filter({ hasText: "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 14 phút." })).toBeVisible();
  await expect(page.getByText(LOGIN_REJECTED, { exact: true })).toHaveCount(0);
  await openRegister(page, api);
  await fillRegister(page);
  await page.getByRole("button", REGISTER_BUTTON).click();
  await expect(page.getByRole("alert").filter({ hasText: "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau 60 phút." })).toBeVisible();
});

test("A4 every form that holds a password input declares method=post; the header search form is left alone", async ({ page, context }) => {
  const api = await installApi(context, { hasSession: false });
  // Reads the refresh count BEFORE navigating and waits for one more: the count is a running total, so
  // a threshold computed after goto() (or an absolute one on a later page) would never wait for THIS page.
  const visit = async (path: string) => {
    const before = api.count("POST", "/auth/refresh");
    await page.goto(path);
    await waitForHydration(page, api, before + 1);
  };
  // The header search box sits in a <Suspense>: wait until both kinds of form are really in the DOM.
  const methods = async () => {
    await page.locator('form[role="search"]').first().waitFor();
    await page.locator("form:has(input[type=password])").first().waitFor();
    return page.evaluate(() => {
      const read = (selector: string) =>
        Array.from(document.querySelectorAll(selector)).map((form) => form.getAttribute("method"));
      return { password: read("form:has(input[type=password])"), search: read('form[role="search"]') };
    });
  };
  const check = async (where: string) => {
    const found = await methods();
    expect(found.password.length, `${where}: the selector must find a form`).toBeGreaterThanOrEqual(1);
    for (const method of found.password) expect((method ?? "").toLowerCase(), where).toBe("post");
    // The search form (shop/search-box.tsx) is deliberately a GET form with no method attribute.
    expect(found.search.length, `${where}: the header search form is expected on every page`).toBeGreaterThanOrEqual(1);
    for (const method of found.search) expect(method, `${where} (search form)`).toBeNull();
  };

  await visit("/login");
  await check("/login");
  await visit("/register");
  await check("/register");
  // A well-formed token in the fragment (same shape as password-reset.spec.ts) makes the page show its form.
  await visit(`/reset-password#token=${"A".repeat(20)}_-${"z".repeat(21)}`);
  await check("/reset-password");

  // /account: the link-password form only exists for a signed-in user with a password, after "Liên kết Google".
  api.hasSession = true;
  await visit("/account");
  await page.getByRole("button", { name: "Liên kết Google", exact: true }).click();
  await expect(page.getByLabel("Nhập mật khẩu để liên kết Google")).toBeVisible();
  await check("/account");
});

// ---------------------------------------------------------------------------------------------
// R1 / R2: session checks made by the frontend (evidence, not a verdict)
// ---------------------------------------------------------------------------------------------

test("R1 number of POST /auth/refresh on a first load of / and of /checkout (recorded)", async ({ browser }) => {
  const counts: Record<string, number> = {};
  for (const path of ["/", "/checkout"]) {
    const context = await browser.newContext();
    const page = await context.newPage();
    const api = await installApi(context);
    await page.goto(path);
    await waitForHydration(page, api);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500); // late callers would show up here
    counts[path] = api.count("POST", "/auth/refresh");
    await context.close();
  }
  test.info().annotations.push({ type: "refresh-count", description: JSON.stringify(counts) });
  console.log(`R1 POST /auth/refresh on first load: ${JSON.stringify(counts)}`);
  expect(counts["/"]).toBe(1);
});

test("R2 an order page shares the one session: a single refresh on load, no second login or restore button", async ({ page, context }) => {
  // Order pages used to keep their own session next to AuthProvider; two refreshes with the same
  // cookie at once look like token reuse to Identity and end the whole session.
  let inFlight = 0;
  let maxInFlight = 0;
  const api = await installApi(context, {
    refresh: async () => {
      inFlight++;
      maxInFlight = Math.max(maxInFlight, inFlight);
      await new Promise((resolve) => setTimeout(resolve, 500));
      inFlight--;
      return { status: 200, json: token() };
    },
  });
  await page.goto("/checkout");
  await waitForHydration(page, api);
  await expect(page.getByRole("link", { name: USER.fullName })).toBeVisible({ timeout: 8000 });
  await page.waitForTimeout(300);
  expect(api.count("POST", "/auth/refresh")).toBe(1);
  expect(maxInFlight).toBe(1);
  await expect(page.getByRole("button", { name: "Khôi phục phiên đã đăng nhập" })).toHaveCount(0);
  await expect(page.getByLabel("Mật khẩu", { exact: true })).toHaveCount(0);
});
