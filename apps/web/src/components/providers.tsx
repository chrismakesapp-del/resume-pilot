"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Account, User } from "@resumepilot/shared-types";
import {
  getStoredAccountId,
  restoreSessionIfNeeded,
  setSessionTokens,
  setStoredAccountId,
  webApi,
} from "@/lib/api";

interface WorkspaceContextValue {
  user: User | null;
  accounts: Account[];
  activeAccount: Account | null;
  loading: boolean;
  darkMode: boolean;
  toggleDarkMode: () => void;
  setActiveAccountId: (id: string) => void;
  refreshWorkspace: () => Promise<void>;
  signInWithTokens: (access: string, refresh: string, defaultAccountId?: string | null) => Promise<void>;
  signOut: () => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(() => new QueryClient());
  const [user, setUser] = useState<User | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [activeAccountId, setActiveAccountIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    const savedTheme = localStorage.getItem("rp_theme");
    const isDark = savedTheme === "dark";
    setDarkMode(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  const toggleDarkMode = useCallback(() => {
    setDarkMode((prev) => {
      const next = !prev;
      document.documentElement.classList.toggle("dark", next);
      localStorage.setItem("rp_theme", next ? "dark" : "light");
      return next;
    });
  }, []);

  const setActiveAccountId = useCallback((id: string) => {
    setActiveAccountIdState(id);
    setStoredAccountId(id);
  }, []);

  const refreshWorkspace = useCallback(async () => {
    const restored = await restoreSessionIfNeeded();
    if (!restored) {
      setUser(null);
      setAccounts([]);
      setActiveAccountIdState(null);
      setLoading(false);
      return;
    }
    try {
      const [me, accs] = await Promise.all([webApi.me(), webApi.listAccounts()]);
      setUser(me);
      setAccounts(accs);
      const savedId = getStoredAccountId();
      const chosen = accs.find((a) => a.id === savedId)?.id || accs[0]?.id || null;
      setActiveAccountIdState(chosen);
      if (chosen) setStoredAccountId(chosen);
    } catch {
      setSessionTokens(null, null);
      setUser(null);
      setAccounts([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshWorkspace();
  }, [refreshWorkspace]);

  const signInWithTokens = useCallback(
    async (access: string, refresh: string, defaultAccountId?: string | null) => {
      setSessionTokens(access, refresh);
      if (defaultAccountId) setStoredAccountId(defaultAccountId);
      setLoading(true);
      await refreshWorkspace();
    },
    [refreshWorkspace]
  );

  const signOut = useCallback(async () => {
    await webApi.logout().catch(() => {});
    setSessionTokens(null, null);
    setStoredAccountId(null);
    setUser(null);
    setAccounts([]);
    setActiveAccountIdState(null);
    queryClient.clear();
  }, [queryClient]);

  const activeAccount = accounts.find((a) => a.id === activeAccountId) || accounts[0] || null;

  return (
    <QueryClientProvider client={queryClient}>
      <WorkspaceContext.Provider
        value={{
          user,
          accounts,
          activeAccount,
          loading,
          darkMode,
          toggleDarkMode,
          setActiveAccountId,
          refreshWorkspace,
          signInWithTokens,
          signOut,
        }}
      >
        {children}
      </WorkspaceContext.Provider>
    </QueryClientProvider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspace must be used inside Providers");
  return ctx;
}
