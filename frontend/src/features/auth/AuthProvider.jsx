import { useCallback, useEffect, useMemo, useState } from "react";
import * as authApi from "../../api/auth.js";
import { AuthContext } from "./authContext.js";

// Knows who is logged in. On first load it asks the backend (/api/auth/me), so a refresh keeps you logged in.
export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    authApi
      .getMe()
      .then((data) => setUser(data.user))
      .catch(() => setUser(null))
      .finally(() => setChecking(false));
  }, []);

  const login = useCallback(async (email, password) => setUser((await authApi.login(email, password)).user), []);
  const signup = useCallback(async (email, password) => setUser((await authApi.signup(email, password)).user), []);
  const logout = useCallback(async () => {
    await authApi.logout().catch(() => {});
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, checking, login, signup, logout }), [user, checking, login, signup, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
