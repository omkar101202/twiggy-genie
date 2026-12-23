import { request } from "./client.js";

// Never send prices, totals or a spending limit: the server calculates the bill, and a limit is set in chat.
export const previewOrder = () => request("/api/orders/preview", { method: "POST", body: {} });
export const placeOrder = (confirmationId) =>
  request("/api/orders", { method: "POST", body: { confirmation_id: confirmationId } });
export const getOrders = () => request("/api/orders");
export const getOrder = (id) => request(`/api/orders/${encodeURIComponent(id)}`);
// For EventSource, which sends the login cookie (same site) but no other headers.
export const orderStreamUrl = (id) => `/api/orders/${encodeURIComponent(id)}/stream`;
export const cancelOrder =(id) => request(`/api/orders/${encodeURIComponent(id)}/cancel`, { method: "POST" });
