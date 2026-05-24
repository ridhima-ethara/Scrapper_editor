import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from "react";
import axios from "axios";
import { getApiBaseUrl } from "@/lib/backend";

const API = getApiBaseUrl();
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);      // null = checking
  const [loading, setLoading] = useState(true);

  const checkAuth = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/auth/me`, { withCredentials: true });
      setUser(data);
    } catch {
      setUser(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { checkAuth(); }, [checkAuth]);

  const login = async (email, password) => {
    const { data } = await axios.post(`${API}/auth/login`, { email, password }, { withCredentials: true });
    setUser(data);
    return data;
  };

  const register = async (name, email, password) => {
    const { data } = await axios.post(`${API}/auth/register`, { name, email, password }, { withCredentials: true });
    setUser(data);
    return data;
  };

  const logout = async () => {
    await axios.post(`${API}/auth/logout`, {}, { withCredentials: true });
    setUser(false);
  };

  const switchRole = useCallback(async (role) => {
    const { data } = await axios.post(`${API}/auth/switch-role`, { role }, { withCredentials: true });
    // Refresh /auth/me so user.role reflects the new active role everywhere.
    await checkAuth();
    return data;
  }, [checkAuth]);

  // Stabilise the context value so consumers don't re-render on every
  // AuthProvider re-render (only when `user` or `loading` actually change).
  const value = useMemo(
    () => ({ user, loading, login, register, logout, checkAuth, switchRole }),
    [user, loading, checkAuth, switchRole],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be inside AuthProvider");
  return ctx;
}
