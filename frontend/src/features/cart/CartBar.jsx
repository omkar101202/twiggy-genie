import { Link } from "react-router-dom";
import { useCart } from "./useCart.js";

// Sticky bar at the bottom of a menu when the cart has dishes from this restaurant.
export default function CartBar({ restaurantId }) {
  const { cart } = useCart();
  if (!cart?.item_count || cart.restaurant?.id !== restaurantId) return null;
  return (
    <Link
      to="/cart"
      className="sticky bottom-4 mt-4 flex items-center justify-between rounded-xl bg-green-700 px-5 py-3 font-semibold text-white shadow-lg hover:bg-green-800"
    >
      <span>
        {cart.item_count} {cart.item_count === 1 ? "item" : "items"} · ₹{cart.total}
      </span>
      <span>View cart →</span>
    </Link>
  );
}
