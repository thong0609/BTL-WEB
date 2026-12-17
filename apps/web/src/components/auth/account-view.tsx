"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { SignInMethods } from "./sign-in-methods";
import { AddressBook } from "./address-book";
import { EmailVerifyNotice } from "./email-verify-notice";
import { PrivacyConsentNotice } from "./privacy-consent-notice";
import { roleLabel, statusLabel } from "@/lib/auth/account";
import { isActiveUser } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import type { AuthUser } from "@/lib/auth/session";
import { useMessages } from "@/i18n/client";

export function AccountView() {
  const auth = useAuth();
  const m = useMessages();
  const [fresh, setFresh] = useState<AuthUser | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const { authorizedRequest, logout } = auth;

  // Read the profile from the server, not only from the login response: this also notices an
  // account that was disabled after the session started.
  useEffect(() => {
    let cancelled = false;
    authorizedRequest<AuthUser>("/users/me")
      .then((profile) => {
        if (cancelled) return;
        if (!isActiveUser(profile)) {
          logout().catch(() => undefined);
          return;
        }
        setFresh(profile);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [authorizedRequest, logout]);

  const user = fresh ?? auth.state.user;
  if (user === null) return null;

  async function onLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // The local session is cleared even when the server call failed.
    } finally {
      setLoggingOut(false);
    }
  }

  const initials = user.fullName.trim().split(/\s+/).filter(Boolean).slice(-2).map((w) => w[0]).join("").toUpperCase() || "?";
  const menuLink = "block rounded-lg px-3 py-2 text-sm font-medium text-ink-soft hover:bg-cobalt-wash hover:text-cobalt aria-[current=page]:bg-cobalt-wash aria-[current=page]:text-cobalt";

  return (
    <main className="page-main">
      <h1 className="page-title">{m.account.title}</h1>
      <div className="grid gap-5 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <aside className="panel h-fit p-5">
          <div className="flex items-center gap-3">
            <span aria-hidden="true" className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-cobalt font-display text-lg font-bold text-white">{initials}</span>
            <div className="min-w-0">
              <p className="truncate font-semibold text-ink">{user.fullName}</p>
              <p className="truncate text-xs text-muted">{user.email}</p>
            </div>
          </div>
          <nav aria-label={m.account.menu} className="mt-5 space-y-1 border-t border-rule pt-4">
            <Link href="/account" aria-current="page" className={menuLink}>{m.account.details}</Link>
            {user.role === "CUSTOMER" && <Link href="/orders" className={menuLink}>{m.nav.myOrders}</Link>}
            <Link href="/track" className={menuLink}>{m.footer.trackOrder}</Link>
          </nav>
          <button type="button" onClick={onLogout} disabled={loggingOut} className="btn-secondary mt-5 w-full">
            {loggingOut ? m.account.loggingOut : m.account.logout}
          </button>
        </aside>
        <div className="min-w-0">
          <section className="panel" aria-labelledby="account-details-title">
            <h2 id="account-details-title" className="text-xl font-bold">{m.account.details}</h2>
            <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-sm text-muted">{m.auth.fullName}</dt>
                <dd className="mt-0.5 font-medium">{user.fullName}</dd>
              </div>
              <div>
                <dt className="text-sm text-muted">{m.auth.email}</dt>
                <dd className="mt-0.5 font-medium">{user.email}{user.role === "CUSTOMER" ? <span className={`ml-2 text-xs ${user.emailVerified === false ? "text-bad" : "text-ok"}`}>({user.emailVerified === false ? m.verifyEmail.unverified : m.verifyEmail.verified})</span> : null}</dd>
              </div>
              <div>
                <dt className="text-sm text-muted">{m.account.role}</dt>
                <dd className="mt-0.5 font-medium">{roleLabel(user.role, m)}</dd>
              </div>
              <div>
                <dt className="text-sm text-muted">{m.account.status}</dt>
                <dd className="mt-0.5 font-medium">{statusLabel(user.status, m)}</dd>
              </div>
            </dl>
            {loadFailed ? (
              <p role="alert" className="mt-4 text-xs text-bad">
                {m.account.stale}
              </p>
            ) : null}
            <EmailVerifyNotice user={user} request={authorizedRequest} className="mt-6" />
            {isActiveUser(user) ? <PrivacyConsentNotice user={user} request={authorizedRequest} className="mt-6" /> : null}
          </section>
          <SignInMethods />
          {user.role === "CUSTOMER" && isActiveUser(user) ? <AddressBook /> : null}
        </div>
      </div>
    </main>
  );
}
