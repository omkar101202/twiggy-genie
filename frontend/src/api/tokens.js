import { request } from "./client.js";

// Access keys (tokens) for the user's own AI assistant (MCP). The raw key comes back only once, from createToken.
export const listTokens = () => request("/api/tokens");
export const createToken = (label) => request("/api/tokens", { method: "POST", body: label ? { label } : {} });
export const revokeToken = (id) => request(`/api/tokens/${encodeURIComponent(id)}`, { method: "DELETE" });

// Where assistants connect: the site's own address, so the live site shows the live address.
// In development the page runs on Vite (:5173) while MCP is on the backend (:8000).
export function mcpUrl() {
  const { origin, hostname, port } = window.location;
  return port === "5173" ? `http://${hostname}:8000/mcp` : `${origin}/mcp`;
}
