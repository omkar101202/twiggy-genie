import { request } from "./client.js";

// Never send prices or totals: the server calculates them.
export const previewOrder = (maxTotal) =>
  request("/api/orders/preview", { method: "POST", body: maxTotal ? { max_total: maxTotal } : {} });
export const placeOrder = (confirmationId) =>
  request("/api/orders", { method: "POST", body: { confirmation_id: confirmationId } });
export const getOrders = () => request("/api/orders");
export const getOrder = (id) => request(`/api/orders/${encodeURIComponent(id)}`);
export const cancelOrder = (id) => request(`/api/orders/${encodeURIComponent(id)}/cancel`, { method: "POST" });
