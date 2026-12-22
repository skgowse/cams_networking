"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { fetchCurrentUser, loginWithPassword } from "@/services/api";
import type { RoleName, UserProfile } from "@/types/platform";

interface AuthContextValue {
  accessToken: string | null;
  user: UserProfile | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  logout: () => void;
  hasAnyRole: (...roles: RoleName[]) => boolean;
}

const STORAGE_KEY = "smartattend-session-v1";

const AuthContext = createContext<AuthContextValue>({
  accessToken: null,
  user: null,
  isLoading: true,
  login: async () => {
    throw new Error("AuthProvider not mounted");
  },
  logout: () => {},
  hasAnyRole: () => false,
});

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) {
      setIsLoading(false);
      return;
    }
    try {
      const parsed = JSON.parse(raw) as { accessToken?: string };
      if (!parsed.accessToken) {
        setIsLoading(false);
        return;
      }
      fetchCurrentUser(parsed.accessToken)
        .then((profile) => {
          setAccessToken(parsed.accessToken ?? null);
          setUser(profile);
        })
        .catch(() => {
          window.sessionStorage.removeItem(STORAGE_KEY);
        })
        .finally(() => setIsLoading(false));
    } catch {
      window.sessionStorage.removeItem(STORAGE_KEY);
      setIsLoading(false);
    }
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await loginWithPassword(email, password);
    setAccessToken(res.access_token);
    setUser(res.user);
    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ accessToken: res.access_token, refreshToken: res.refresh_token })
    );
    return res.user;
  }, []);

  const logout = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    window.sessionStorage.removeItem(STORAGE_KEY);
  }, []);

  const hasAnyRole = useCallback(
    (...roles: RoleName[]) => Boolean(user && roles.some((r) => user.roles.includes(r))),
    [user]
  );

  return (
    <AuthContext.Provider value={{ accessToken, user, isLoading, login, logout, hasAnyRole }}>
      {children}
    </AuthContext.Provider>
  );
}
