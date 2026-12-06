"use client";

import { useEffect, useState } from "react";
import { AuthCard } from "./auth-card";
import { SignInMethods } from "./sign-in-methods";
import { roleLabel, statusLabel } from "@/lib/auth/account";
import { isActiveUser } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import type { AuthUser } from "@/lib/auth/session";

export function AccountView() {
  const auth = useAuth();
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
    <AuthCard title="Tài khoản của tôi">
      <dl className="space-y-3 text-sm">
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-neutral-500">Họ và tên</dt>
          <dd>{user.fullName}</dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-neutral-500">Email</dt>
          <dd>{user.email}</dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-neutral-500">Vai trò</dt>
          <dd>{roleLabel(user.role)}</dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-neutral-500">Trạng thái</dt>
          <dd>{statusLabel(user.status)}</dd>
        </div>
      </dl>
      {loadFailed ? (
        <p role="alert" className="mt-4 text-xs text-red-700">
          Không tải được thông tin mới nhất. Đang hiển thị thông tin từ lần đăng nhập.
        </p>
      ) : null}
      <SignInMethods />
      <button
        type="button"
        onClick={onLogout}
        disabled={loggingOut}
        className="mt-6 w-full py-2 px-4 border border-black rounded text-sm font-semibold hover:bg-neutral-100 disabled:bg-neutral-100"
      >
        {loggingOut ? "Đang đăng xuất..." : "Đăng xuất"}
      </button>
    </AuthCard>
  );
}
