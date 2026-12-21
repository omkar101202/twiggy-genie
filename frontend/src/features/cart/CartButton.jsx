import { Link } from "react-router-dom";
import { useCart } from "./useCart.js";

// Header link to the cart with the number of items.
export default function CartButton() {
  const { cart } = useCart();
  const count = cart?.item_count ?? 0;
  return (
    <Link
      to="/cart"
      className="relative flex items-center gap-1 text-sm font-medium text-gray-700 hover:text-orange-600"
      aria-label={`Cart, ${count} ${count === 1 ? "item" : "items"}`}
    >
      <span className="text-lg">🛒</span>
      <span>Cart</span>
      {count > 0 && (
        <span className="absolute -right-3 -top-2 rounded-full bg-orange-600 px-1.5 text-xs font-bold text-white">{count}</span>
      )}
    </Link>
  );
}
