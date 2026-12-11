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
      <main className="flex min-h-[60vh] items-center justify-center px-4 text-ink">
        <p role="alert" className="text-sm">Bạn không có quyền truy cập trang này.</p>
      </main>
    );
  }

  return (
    <main className="flex min-h-[60vh] items-center justify-center px-4 text-ink">
      {auth.restoreFailed && decision.kind === "loading" ? (
        <div className="text-center text-sm">
          <p role="alert">Không kiểm tra được phiên đăng nhập. Vui lòng thử lại.</p>
          <button
            type="button"
            onClick={auth.retryRestore}
            className="btn-primary mt-3 py-2"
          >
            Thử lại
          </button>
        </div>
      ) : (
        <p role="status" className="text-sm text-ink-soft">Đang kiểm tra phiên đăng nhập...</p>
      )}
    </main>
  );
}
