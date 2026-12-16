"use client";

import { useEffect, useState } from "react";
import { AuthCard } from "./auth-card";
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

  return (
    <AuthCard title={m.account.title}>
      <dl className="space-y-3 text-sm">
        <div>
          <dt className="text-sm text-muted">{m.auth.fullName}</dt>
          <dd>{user.fullName}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">{m.auth.email}</dt>
          <dd>{user.email}{user.role === "CUSTOMER" ? <span className={`ml-2 text-xs ${user.emailVerified === false ? "text-bad" : "text-ok"}`}>({user.emailVerified === false ? m.verifyEmail.unverified : m.verifyEmail.verified})</span> : null}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">{m.account.role}</dt>
          <dd>{roleLabel(user.role, m)}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">{m.account.status}</dt>
          <dd>{statusLabel(user.status, m)}</dd>
        </div>
      </dl>
      {loadFailed ? (
        <p role="alert" className="mt-4 text-xs text-bad">
          {m.account.stale}
        </p>
      ) : null}
      <EmailVerifyNotice user={user} request={authorizedRequest} className="mt-6" />
      {isActiveUser(user) ? <PrivacyConsentNotice user={user} request={authorizedRequest} className="mt-6" /> : null}
      <SignInMethods />
      {user.role === "CUSTOMER" && isActiveUser(user) ? <AddressBook /> : null}
      <button
        type="button"
        onClick={onLogout}
        disabled={loggingOut}
        className="btn-secondary mt-6 w-full"
      >
        {loggingOut ? m.account.loggingOut : m.account.logout}
      </button>
    </AuthCard>
  );
}
