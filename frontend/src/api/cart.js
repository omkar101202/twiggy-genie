import { request } from "./client.js";

export const getCart = () => request("/api/cart");
// change: { dish_id, quantity?, mode?: "add" | "set", replace_cart?, exclude_allergens? }
export const changeCart = (change) => request("/api/cart", { method: "PATCH", body: change });
export const emptyCart = () => request("/api/cart", { method: "DELETE" });
