"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { api, json, tokens } from "./api";
import type { TokenPair, User } from "./types";

type AuthState = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Tokens live in localStorage, so the session is only known in the browser.
    const session = tokens.access ? api<User>("/users/me") : Promise.resolve(null);
    session
      .then(setUser)
      .catch(() => tokens.clear())
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    // The login endpoint uses the OAuth2 form format (so /docs "Authorize" works too).
    const form = new URLSearchParams({ username: email, password });
    tokens.save(await api<TokenPair>("/auth/login", { method: "POST", body: form }));
    setUser(await api<User>("/users/me"));
  }, []);

  const register = useCallback(
    async (fullName: string, email: string, password: string) => {
      await api<User>("/auth/register", json({ full_name: fullName, email, password }));
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(() => {
    tokens.clear();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
