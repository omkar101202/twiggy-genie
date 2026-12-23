import { Link } from "react-router-dom";
import { useCart } from "./useCart.js";

// Header cart icon with the number of items.
export default function CartButton() {
  const { cart } = useCart();
  const count = cart?.item_count ?? 0;
  return (
    <Link
      to="/cart"
      className="relative flex h-9 w-9 items-center justify-center rounded-full text-lg hover:bg-orange-50"
      aria-label={`Cart, ${count} ${count === 1 ? "item" : "items"}`}
      title="Cart"
    >
      🛒
      {count > 0 && (
        <span className="absolute -right-1 -top-1 min-w-[1.1rem] rounded-full bg-orange-600 px-1 text-center text-[10px] font-bold leading-4 text-white">
          {count}
        </span>
      )}
    </Link>
  );
}
