import { request } from "./client.js";

// Dishes from the user's past orders that they can order right now (cancelled orders never count).
export const getPastOrderDishes = () => request("/api/suggestions/past-orders");
