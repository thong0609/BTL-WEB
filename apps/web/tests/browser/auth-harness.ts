import type { BrowserContext, Page, Route } from "@playwright/test";

// Test-only stubs. There is no Identity, Gateway or Google behind these routes: every /api/v1/**
// request is answered here, and the "Google popup" is a same-origin page served by this file.
// Routes are installed on the context (not the page) so popups opened by the app are covered too.

export const USER = {
  id: "10000000-0000-4000-8000-000000000001",
  email: "ui@example.test",
  fullName: "Khách kiểm thử",
  role: "CUSTOMER" as const,
  status: "ACTIVE" as const,
  emailVerified: true as boolean,
};

export const STUB_PATH = "/__google-stub/popup";
/** Same machine, different origin: used to send a message the app must not accept. */
export const OTHER_ORIGIN = "http://localhost:3191";

export type Reply = { status: number; json?: unknown; headers?: Record<string, string>; delayMs?: number };
export type Call = { method: string; path: string; query: URLSearchParams; body: unknown; headers: Record<string, string>; at: number };

export type PopupMode =
  | { mode: "success"; via?: "both" | "pm" | "bc" }
  | { mode: "error"; code: string; via?: "both" | "pm" | "bc" }
  | { mode: "close"; afterMs?: number }
  | { mode: "hold" }
  // Two conflicting answers: an error through postMessage, then a success through BroadcastChannel.
  | { mode: "conflict" };

export type Api = {
  /** Does the refresh cookie "exist" on the stub server? Drives POST /auth/refresh and GET /users/me. */
  hasSession: boolean;
  /** Overrides POST /auth/refresh. `n` counts refresh calls from 1. Default: 200 when hasSession, else 401. */
  refresh?: (n: number) => Reply | Promise<Reply>;
  login?: (n: number) => Reply | Promise<Reply>;
  register?: (n: number) => Reply | Promise<Reply>;
  linkBegin?: (n: number) => Reply | Promise<Reply>;
  /** POST /auth/password/forgot. Default: 202 with no body. */
  forgot?: (n: number) => Reply | Promise<Reply>;
  /** POST /auth/password/reset. Default: 204. */
  reset?: (n: number) => Reply | Promise<Reply>;
  /** The signed-in user (refresh, login, /users/me). Default: USER, verified. */
  user: typeof USER;
  /** POST /auth/email/verify. Default: 204, and the user becomes verified (DEC-33). */
  verify?: (n: number) => Reply | Promise<Reply>;
  /** POST /users/me/email-verification. Default: 202 with no body. */
  resend?: (n: number) => Reply | Promise<Reply>;
  identities: { hasPassword: boolean; google: string | null };
  /** What the popup page does when the app opens /auth/google/start?display=popup (the stub page is the response). */
  popup: PopupMode;
  /** Server-side effect of the popup reaching the callback successfully (the cookie / the identity). */
  serverCompletesGoogle: boolean;
  /** Where /auth/google/start?display=redirect sends the browser. */
  redirectTo?: string;
  calls: Call[];
  count(method: string, path: string): number;
  find(method: string, path: string): Call[];
};

export function token(user = USER) {
  return { accessToken: "only-ui-test", expiresIn: 900, user };
}

export function apiError(status: number, code: string) {
  return { status, json: { code, message: "test response", requestId: "ui-test-request" } } satisfies Reply;
}

async function reply(route: Route, value: Reply) {
  if (value.delayMs) await new Promise((resolve) => setTimeout(resolve, value.delayMs));
  if (value.status === 204 || (value.status === 202 && value.json === undefined)) {
    return route.fulfill({ status: value.status, headers: { "Cache-Control": "no-store" } });
  }
  return route.fulfill({
    status: value.status,
    json: value.json ?? {},
    headers: { "Cache-Control": "no-store", ...(value.headers ?? {}) },
  });
}

function popupPage(query: string): string {
  // Same behaviour as the page Identity serves (HTTP-API.md 5A): postMessage to window.opener and a
  // BroadcastChannel message with the same body, then close itself.
  return `<!doctype html><meta charset="utf-8"><title>google stub</title><p>google stub</p><script>
const q = new URLSearchParams(${JSON.stringify(query)});
const mode = q.get("mode"), via = q.get("via") || "both";
const body = mode === "error"
  ? { type: "google-auth", status: "error", code: q.get("code") }
  : { type: "google-auth", status: "success" };
if (mode === "success" || mode === "error") {
  if (via !== "bc") { try { window.opener && window.opener.postMessage(body, location.origin); } catch (e) {} }
  if (via !== "pm") { const c = new BroadcastChannel("commerce-google-auth"); c.postMessage(body); setTimeout(() => c.close(), 50); }
  setTimeout(() => window.close(), 150);
} else if (mode === "close") {
  setTimeout(() => window.close(), Number(q.get("after")) || 300);
} else if (mode === "conflict") {
  try { window.opener.postMessage({ type: "google-auth", status: "error", code: "GOOGLE_AUTH_FAILED" }, location.origin); } catch (e) {}
  const c = new BroadcastChannel("commerce-google-auth");
  c.postMessage({ type: "google-auth", status: "success" });
  setTimeout(() => { c.close(); window.close(); }, 150);
} else if (mode === "attack") {
  // Not the popup the app opened: a window that merely has a reference to the app window.
  try { window.opener.postMessage({ type: "google-auth", status: "success" }, "*"); } catch (e) {}
}
</script>`;
}

export async function installApi(context: BrowserContext, initial: Partial<Api> = {}): Promise<Api> {
  const counters = new Map<string, number>();
  const api: Api = {
    hasSession: false,
    identities: { hasPassword: true, google: null },
    popup: { mode: "success" },
    serverCompletesGoogle: true,
    user: USER,
    calls: [],
    count: (method, path) => api.calls.filter((c) => c.method === method && c.path === path).length,
    find: (method, path) => api.calls.filter((c) => c.method === method && c.path === path),
    ...initial,
  };
  const nth = (key: string) => {
    const n = (counters.get(key) ?? 0) + 1;
    counters.set(key, n);
    return n;
  };

  // Opened directly by a test (for example a window that is not the app's popup).
  await context.route((url) => url.pathname === STUB_PATH, (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/html; charset=utf-8",
      body: popupPage(new URL(route.request().url()).search),
      headers: { "Cache-Control": "no-store" },
    }),
  );

  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = request.method();
    let body: unknown = null;
    try {
      body = request.postDataJSON();
    } catch {
      body = request.postData();
    }
    api.calls.push({ method, path, query: url.searchParams, body, headers: request.headers(), at: Date.now() });

    if (path === "/auth/refresh" && method === "POST") {
      const n = nth("refresh");
      if (api.refresh) return reply(route, await api.refresh(n));
      return reply(route, api.hasSession ? { status: 200, json: token(api.user) } : apiError(401, "AUTH_INVALID"));
    }
    if (path === "/auth/login" && method === "POST") {
      const n = nth("login");
      if (api.login) return reply(route, await api.login(n));
      api.hasSession = true;
      return reply(route, { status: 200, json: token(api.user) });
    }
    if (path === "/auth/register" && method === "POST") {
      const n = nth("register");
      if (api.register) return reply(route, await api.register(n));
      return reply(route, { status: 201, json: USER });
    }
    if (path === "/auth/password/forgot" && method === "POST") {
      const n = nth("forgot");
      return reply(route, api.forgot ? await api.forgot(n) : { status: 202 });
    }
    if (path === "/auth/password/reset" && method === "POST") {
      const n = nth("reset");
      return reply(route, api.reset ? await api.reset(n) : { status: 204 });
    }
    if (path === "/auth/email/verify" && method === "POST") {
      const n = nth("verify");
      if (api.verify) return reply(route, await api.verify(n));
      api.user = { ...api.user, emailVerified: true };
      return reply(route, { status: 204 });
    }
    if (path === "/users/me/email-verification" && method === "POST") {
      const n = nth("resend");
      return reply(route, api.resend ? await api.resend(n) : { status: 202 });
    }
    if (path === "/auth/logout") {
      api.hasSession = false;
      return reply(route, { status: 204 });
    }
    if (path === "/users/me") return reply(route, { status: 200, json: api.user });
    // An empty address book (tests/browser/address-book.spec.ts has a working one).
    if (path === "/users/me/addresses" && method === "GET") return reply(route, { status: 200, json: { items: [], limit: 10 } });
    if (path === "/users/me/identities") {
      const { hasPassword, google } = api.identities;
      return reply(route, {
        status: 200,
        json: { hasPassword, identities: google === null ? [] : [{ provider: "GOOGLE", email: google }] },
      });
    }
    if (path === "/auth/google/link/begin") {
      const n = nth("linkBegin");
      return reply(route, api.linkBegin ? await api.linkBegin(n) : { status: 204 });
    }
    if (path === "/auth/google/start") {
      const intent = url.searchParams.get("intent");
      const display = url.searchParams.get("display");
      if (api.serverCompletesGoogle && (api.popup.mode === "success" || api.popup.mode === "close" || display === "redirect")) {
        // Stands for the callback finishing on the server: the refresh cookie / the Google identity now exist.
        if (intent === "link") api.identities.google = "gmail-test@example.test";
        else api.hasSession = true;
      }
      if (display === "redirect") {
        return route.fulfill({ status: 302, headers: { Location: api.redirectTo ?? "/login?google=success", "Cache-Control": "no-store" } });
      }
      const params = new URLSearchParams({ mode: api.popup.mode });
      if ("code" in api.popup) params.set("code", api.popup.code);
      if ("via" in api.popup && api.popup.via) params.set("via", api.popup.via);
      if ("afterMs" in api.popup && api.popup.afterMs) params.set("after", String(api.popup.afterMs));
      // Answered directly, not with a 302: Playwright does not route the request that follows a
      // fulfilled 302, so a redirect to the stub page would reach the real dev server (404).
      return route.fulfill({
        status: 200,
        contentType: "text/html; charset=utf-8",
        body: popupPage(`?${params}`),
        headers: { "Cache-Control": "no-store" },
      });
    }
    return reply(route, apiError(404, "NOT_FOUND"));
  });
  return api;
}

/** Fill and submit the email/password form of /login. */
export async function fillLogin(page: Page, email = USER.email, password = "test-only-password") {
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
}

/** Wait until the app's first POST /auth/refresh has been seen (the page is hydrated and the effect ran). */
export async function waitForHydration(page: Page, api: Api, minRefreshes = 1) {
  const deadline = Date.now() + 20_000;
  while (api.count("POST", "/auth/refresh") < minRefreshes) {
    if (Date.now() > deadline) throw new Error("page never asked for /auth/refresh: not hydrated");
    await page.waitForTimeout(50);
  }
}

/** Exact Vietnamese texts from the handover document, section 4.8. Not imported from src on purpose. */
export const TEXT = {
  ACCOUNT_LINK_REQUIRED: "Email Google này đã có tài khoản. Hãy đăng nhập bằng mật khẩu, rồi liên kết Google trong trang Tài khoản.",
  GOOGLE_AUTH_FAILED: "Đăng nhập Google không thành công. Vui lòng thử lại.",
  GOOGLE_EMAIL_UNVERIFIED: "Google báo email này chưa được xác minh. Hãy xác minh email với Google rồi thử lại.",
  GOOGLE_EMAIL_MISMATCH: "Email của tài khoản Google phải trùng với email tài khoản của bạn.",
  GOOGLE_IDENTITY_TAKEN: "Tài khoản Google này đã được liên kết với một tài khoản khác.",
  GOOGLE_ALREADY_LINKED: "Tài khoản của bạn đã được liên kết với Google.",
  cancelled: "Bạn đã đóng cửa sổ Google trước khi hoàn tất.",
  timeout: "Phiên Google đã hết hạn. Vui lòng thử lại.",
  blocked: "Trình duyệt đã chặn cửa sổ Google. Hãy cho phép cửa sổ bật lên cho trang này rồi thử lại.",
  network: "Không kết nối được máy chủ. Vui lòng thử lại sau.",
  linked: "Đã liên kết tài khoản Google.",
  wrongPassword: "Mật khẩu không đúng.",
} as const;

export const GOOGLE_CODES = [
  "ACCOUNT_LINK_REQUIRED",
  "GOOGLE_AUTH_FAILED",
  "GOOGLE_EMAIL_UNVERIFIED",
  "GOOGLE_EMAIL_MISMATCH",
  "GOOGLE_IDENTITY_TAKEN",
  "GOOGLE_ALREADY_LINKED",
] as const;
