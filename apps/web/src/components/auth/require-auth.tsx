"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import type { ReactNode } from "react";
import { decideAccess } from "@/lib/auth/guard";
import { useAuth } from "@/lib/auth/provider";
import type { AuthUser } from "@/lib/auth/session";

/** Shows its children only to a signed-in user (optionally with a given role). */
export function RequireAuth({ role, children }: { role?: AuthUser["role"]; children: ReactNode }) {
  const auth = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const decision = decideAccess(auth.state, { path: pathname, role });
  const target = decision.kind === "redirect" ? decision.to : null;
  useEffect(() => {
    if (target !== null) router.replace(target);
  }, [target, router]);

  if (decision.kind === "allow") return <>{children}</>;

  if (decision.kind === "forbidden") {
    return (
      <main className="min-h-screen bg-neutral-50 text-black flex items-center justify-center px-4">
        <p role="alert" className="text-sm">Bạn không có quyền truy cập trang này.</p>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-neutral-50 text-black flex items-center justify-center px-4">
      {auth.restoreFailed && decision.kind === "loading" ? (
        <div className="text-center text-sm">
          <p role="alert">Không kiểm tra được phiên đăng nhập. Vui lòng thử lại.</p>
          <button
            type="button"
            onClick={auth.retryRestore}
            className="mt-3 py-1.5 px-4 bg-black text-white rounded text-xs font-semibold hover:bg-neutral-800"
          >
            Thử lại
          </button>
        </div>
      ) : (
        <p role="status" className="text-sm text-neutral-600">Đang kiểm tra phiên đăng nhập...</p>
      )}
    </main>
  );
}
