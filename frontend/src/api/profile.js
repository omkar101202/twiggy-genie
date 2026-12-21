import { request } from "./client.js";

export const getProfileOptions = () => request("/api/profile/options");
export const getProfile = () => request("/api/profile");
export const saveProfile = (profile) => request("/api/profile", { method: "PUT", body: profile });
