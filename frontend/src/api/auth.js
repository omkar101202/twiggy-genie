import { request } from "./client.js";

export const signup = (email, password) => request("/api/auth/signup", { method: "POST", body: { email, password } });
export const login = (email, password) => request("/api/auth/login", { method: "POST", body: { email, password } });
export const logout = () => request("/api/auth/logout", { method: "POST" });
export const getMe = () => request("/api/auth/me");
