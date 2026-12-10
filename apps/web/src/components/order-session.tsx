"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { decideAccess, isSignedIn, loginUrl } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import type { AuthUser } from "@/lib/auth/session";
import { clearOrderSession } from "@/lib/order-intent";
import type { OrderRequester } from "@/lib/orders";

// Order pages use the one session of the site (AuthProvider): there is no second login, no
// second refresh, and logging out anywhere ends access here too.
export type Session = { user: AuthUser; request: OrderRequester };

function clearPendingOrders() {
  try { clearOrderSession(sessionStorage); } catch { /* Storage can be unavailable. */ }
}

/** Site navigation. When a session ends, from any page, this tab's pending order data is dropped. */
export function OrderSessionProvider({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const signedIn = isSignedIn(auth.state);
  const user = signedIn ? auth.state.user : null;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const wasSignedIn = useRef(false);

  useEffect(() => {
    if (wasSignedIn.current && auth.state.status === "anonymous") clearPendingOrders();
    wasSignedIn.current = signedIn;
  }, [auth.state.status, signedIn]);

  async function logout() {
    setBusy(true);
    setError("");
    clearPendingOrders();
    try { await auth.logout(); }
    catch { setError("Đã khóa phiên trên trình duyệt này. Chưa xác nhận được việc đăng xuất trên hệ thống; hãy thử lại khi kết nối phục hồi."); }
    finally { setBusy(false); }
  }

  return <>
    <header className="border-b border-slate-200 bg-white">
      <nav aria-label="Điều hướng chính" className="mx-auto flex max-w-6xl flex-wrap items-center gap-5 px-6 py-5 text-sm">
        <Link href="/" className="mr-auto text-xl font-bold text-teal-800">Commerce</Link>
        <Link href="/checkout">Đặt hàng</Link><Link href="/orders">Đơn của tôi</Link>
        {user?.role === "ADMIN" && <Link href="/admin/orders">Quản lý đơn</Link>}
        {user
          ? <><Link href="/account">{user.fullName}</Link><button type="button" disabled={busy} onClick={() => void logout()} className="text-teal-800 underline">Đăng xuất</button></>
          : auth.state.status === "anonymous" && <Link href="/login" className="text-teal-800 underline">Đăng nhập</Link>}
      </nav>
      {error && <p role="alert" className="order-error mx-auto max-w-6xl px-6 pb-3">{error}</p>}
    </header>
    {children}
  </>;
}

/** Renders order content for a signed-in user of the right role; otherwise sends them to /login. */
export function SessionGate({ admin = false, children }: { admin?: boolean; children: (session: Session) => ReactNode }) {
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
      ? <div className="order-card" role="alert">Không kiểm tra được phiên đăng nhập. <button type="button" onClick={auth.retryRestore} className="text-teal-800 underline">Thử lại</button></div>
      : <p role="status" className="order-card text-sm text-slate-600">Đang kiểm tra phiên đăng nhập…</p>;
  }
  if (session === null) {
    return <section className="order-card mx-auto max-w-md">
      <h2 className="text-xl font-semibold">Đăng nhập để tiếp tục</h2>
      <p className="mt-2 text-sm text-slate-600">Đang chuyển tới trang đăng nhập…</p>
      <Link href={loginUrl(pathname)} className="order-button mt-6 inline-block">Đăng nhập</Link>
    </section>;
  }
  if (admin !== (session.user.role === "ADMIN")) return <div className="order-card" role="alert">{admin ? "Trang này chỉ dành cho quản trị viên." : "Tài khoản quản trị viên không dùng để đặt hàng. Mở trang quản lý đơn để tiếp tục."} <Link href={admin ? "/orders" : "/admin/orders"} className="text-teal-800 underline">Về trang đơn hàng</Link></div>;
  return <div key={session.user.id}>{children(session)}</div>;
}
