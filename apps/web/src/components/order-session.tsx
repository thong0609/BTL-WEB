"use client";

import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useMessages } from "@/i18n/client";
import { decideAccess, isSignedIn, loginUrl } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import type { AuthUser } from "@/lib/auth/session";
import { clearOrderSession } from "@/lib/order-intent";
import type { OrderRequester } from "@/lib/orders";
import { SiteHeader } from "@/components/shop/site-header";

// Order pages use the one session of the site (AuthProvider): there is no second login, no
// second refresh, and logging out anywhere ends access here too.
export type Session = { user: AuthUser; request: OrderRequester };

/** The signed-in user and the logout action, for the store header and the admin shell alike. */
export type SiteSession = { user: AuthUser | null; anonymous: boolean; busy: boolean; logout: () => void };
const SiteSessionContext = createContext<SiteSession>({ user: null, anonymous: false, busy: false, logout: () => {} });
export function useSiteSession(): SiteSession {
  return useContext(SiteSessionContext);
}

/** /admin and everything under it has its own layout instead of the store's header and footer. */
export function isAdminPath(pathname: string): boolean {
  return pathname === "/admin" || pathname.startsWith("/admin/");
}

function clearPendingOrders() {
  try { clearOrderSession(sessionStorage); } catch { /* Storage can be unavailable. */ }
}

/** Site navigation. When a session ends, from any page, this tab's pending order data is dropped. */
export function OrderSessionProvider({ children }: { children: ReactNode }) {
  const m = useMessages();
  const auth = useAuth();
  const signedIn = isSignedIn(auth.state);
  const user = signedIn ? auth.state.user : null;
  const [busy, setBusy] = useState(false);
  // A flag, not the text: the message follows the language if it changes meanwhile.
  const [error, setError] = useState(false);
  const wasSignedIn = useRef(false);
  const admin = isAdminPath(usePathname());

  useEffect(() => {
    if (wasSignedIn.current && auth.state.status === "anonymous") clearPendingOrders();
    wasSignedIn.current = signedIn;
  }, [auth.state.status, signedIn]);

  async function logout() {
    setBusy(true);
    setError(false);
    clearPendingOrders();
    try { await auth.logout(); }
    catch { setError(true); }
    finally { setBusy(false); }
  }

  const anonymous = auth.state.status === "anonymous";
  const site = { user, anonymous, busy, logout: () => void logout() };
  return <SiteSessionContext.Provider value={site}>
    {!admin && <SiteHeader user={user} anonymous={anonymous} busy={busy} onLogout={site.logout} />}
    {error && <p role="alert" className="alert-error mx-auto mt-3 max-w-7xl">{m.session.logoutUnconfirmed}</p>}
    {children}
  </SiteSessionContext.Provider>;
}

/** Renders order content for a signed-in user of the right role; otherwise sends them to /login. */
export function SessionGate({ admin = false, children }: { admin?: boolean; children: (session: Session) => ReactNode }) {
  const m = useMessages();
  const auth = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const decision = decideAccess(auth.state, { path: pathname });
  const target = decision.kind === "redirect" ? decision.to : null;
  useEffect(() => { if (target !== null) router.replace(target); }, [target, router]);

  const user = decision.kind === "allow" ? auth.state.user : null;
  const { authorizedRequest } = auth;
  const session = useMemo(() => (user ? { user, request: authorizedRequest } : null), [user, authorizedRequest]);

  if (decision.kind === "loading") {
    return auth.restoreFailed
      ? <div className="panel" role="alert">{m.session.restoreFailed} <button type="button" onClick={auth.retryRestore} className="text-link">{m.session.retry}</button></div>
      : <p role="status" className="panel text-sm text-ink-soft">{m.session.checking}</p>;
  }
  if (session === null) {
    return <section className="panel mx-auto max-w-md">
      <h2 className="text-xl font-semibold">{m.session.signInTitle}</h2>
      <p className="mt-2 text-sm text-ink-soft">{m.session.redirecting}</p>
      <Link href={loginUrl(pathname)} className="btn-primary mt-6 inline-block">{m.session.signIn}</Link>
    </section>;
  }
  if (admin !== (session.user.role === "ADMIN")) return <div className="panel" role="alert">{admin ? m.session.adminOnly : m.session.adminCannotOrder} <Link href={admin ? "/orders" : "/admin/orders"} className="text-link">{m.session.backToOrders}</Link></div>;
  return <div key={session.user.id}>{children(session)}</div>;
}
