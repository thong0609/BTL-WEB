// Pure decisions behind the login, register and account pages. The React components only apply
// what these functions return, so the rules can be tested without a browser.

import { safeRedirectPath } from "./redirect";
import type { AuthUser, SessionState } from "./session";

export type AuthPage = "/login" | "/register";

export type AccessDecision =
  | { kind: "loading" }
  | { kind: "allow" }
  | { kind: "redirect"; to: string }
  | { kind: "forbidden" };

export type GuestDecision = { kind: "loading" } | { kind: "stay" } | { kind: "redirect"; to: string };

// A user the server reports as anything but ACTIVE is treated as signed out: Inventory and the
// other services refuse them too, so the UI must not show them as logged in.
export function isActiveUser(user: AuthUser | null): user is AuthUser {
  return user !== null && user.status === "ACTIVE";
}

export function isSignedIn(state: SessionState): boolean {
  return state.status === "authenticated" && isActiveUser(state.user);
}

/** `/login` or `/register`, carrying the page to return to as `?next=` when it is not the home page. */
export function authPageUrl(page: AuthPage, next: string | null | undefined): string {
  const target = safeRedirectPath(next, "/");
  return target === "/" ? page : `${page}?next=${encodeURIComponent(target)}`;
}

/** Where a protected page sends someone who is not signed in. */
export function loginUrl(currentPath: string): string {
  return authPageUrl("/login", currentPath);
}

export function decideAccess(
  state: SessionState,
  options: { path: string; role?: AuthUser["role"] },
): AccessDecision {
  if (state.status === "unknown") return { kind: "loading" };
  if (!isSignedIn(state)) return { kind: "redirect", to: loginUrl(options.path) };
  if (options.role !== undefined && state.user?.role !== options.role) return { kind: "forbidden" };
  return { kind: "allow" };
}

/** For the login and register pages: someone already signed in has nothing to do there. */
export function decideGuestOnly(state: SessionState, next: string | null | undefined): GuestDecision {
  if (state.status === "unknown") return { kind: "loading" };
  if (isSignedIn(state)) return { kind: "redirect", to: safeRedirectPath(next, "/") };
  return { kind: "stay" };
}
