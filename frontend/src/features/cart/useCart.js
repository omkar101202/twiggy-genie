import { useContext } from "react";
import { CartContext } from "./cartContext.js";

// { cart, loading, quantityOf(dishId), change(body), empty(), refresh() }
export function useCart() {
  return useContext(CartContext);
}
