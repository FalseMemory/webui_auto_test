import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { apiAuth, clearToken, getToken, setToken } from "./api/client";
import type { User } from "./api/types";

interface AuthState {
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState>({
  user: null,
  login: async () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    if (getToken()) {
      apiAuth
        .me()
        .then(setUser)
        .catch(() => clearToken());
    }
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const resp = await apiAuth.login(username, password);
    // 后端返回 camelCase（accessToken / displayName / roleLabel）
    setToken(resp.accessToken);
    setUser(resp.user);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, login, logout }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/** 角色工具：与后端 RBAC 对齐 */
export const can = {
  managePage: (u: User | null) => u?.role === "engineer" || u?.role === "lead",
  runTest: (u: User | null) => u?.role === "engineer" || u?.role === "lead",
  reviewDiff: (u: User | null) => u?.role === "engineer" || u?.role === "lead",
  fixDefect: (u: User | null) => u?.role === "developer" || u?.role === "lead",
  verifyDefect: (u: User | null) => u?.role === "engineer" || u?.role === "lead",
  closeDefect: (u: User | null) => u?.role === "engineer" || u?.role === "lead",
  exportReport: (u: User | null) => u?.role === "lead",
  deleteAnything: (u: User | null) => u?.role === "lead",
};
