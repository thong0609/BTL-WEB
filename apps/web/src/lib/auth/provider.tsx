"use client";

import { createContext, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import { setAccessTokenSource } from "./admin-token";
import { createSessionManager } from "./session";
import type { AuthUser, SessionManager, SessionState } from "./session";

// What the server renders and what the first client render shows: nobody is known yet.
const SERVER_STATE: SessionState = { status: "unknown", user: null };

type AuthContextValue = {
  state: SessionState;
  /** The first session check failed for a reason other than "no session" (network, 5xx). */
  restoreFailed: boolean;
  retryRestore: () => void;
  /** Ask the server for the session now (e.g. after Google set the refresh cookie). Rejects on network/5xx. */
  restore: SessionManager["restore"];
  login: (email: string, password: string) => Promise<AuthUser>;
  register: (email: string, fullName: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  authorizedRequest: SessionManager["authorizedRequest"];
};

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Owns one session manager for the browser tab and shares it through context. The manager is
 * created per mounted provider (never at module level), so server renders never share a session.
 */
export function AuthProvider({ children, manager: injected }: { children: ReactNode; manager?: SessionManager }) {
  const [manager] = useState(() => injected ?? createSessionManager());
  const state = useSyncExternalStore(manager.subscribe, manager.getState, () => SERVER_STATE);
  const [restoreFailed, setRestoreFailed] = useState(false);

  // Ask the server whether the refresh cookie still holds a session. React may run this effect
  // twice in development; the session manager shares one refresh between concurrent callers.
  useEffect(() => {
    let cancelled = false;
    manager.restore().catch(() => {
      if (!cancelled) setRestoreFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [manager]);

  // Code outside React (Catalog admin API helpers) asks for the token through this bridge. Before
  // the first session check has finished, wait for it instead of answering "signed out".
  useEffect(
    () =>
      setAccessTokenSource(async () => {
        if (manager.getState().status === "unknown") await manager.restore().catch(() => undefined);
        return manager.getAccessToken();
      }),
    [manager],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      state,
      restoreFailed,
      retryRestore: () => {
        setRestoreFailed(false);
        manager.restore().catch(() => setRestoreFailed(true));
      },
      restore: manager.restore,
      // A successful sign-in proves the server is reachable, so the old "could not check" notice goes.
      login: async (email, password) => {
        const user = await manager.login(email, password);
        setRestoreFailed(false);
        return user;
      },
      register: manager.register,
      logout: manager.logout,
      authorizedRequest: manager.authorizedRequest,
    }),
    [manager, state, restoreFailed],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (value === null) throw new Error("useAuth must be used inside <AuthProvider>.");
  return value;
}
