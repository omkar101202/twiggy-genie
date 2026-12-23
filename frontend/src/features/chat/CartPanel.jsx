import { Link } from "react-router-dom";
import { useCart } from "../cart/useCart.js";

// The live cart's contents: the real cart from GET /api/cart, reloaded after every cart tool Genie runs.
// Used by the slim side panel on wide screens and by the floating cart on a phone.
export function CartContents({ onOpenCart }) {
  const { cart, loading } = useCart();
  const items = cart?.items ?? [];
  const avoiding = (cart?.extra_allergens ?? []).map((a) => a.replaceAll("_", " ")).join(", ");

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-900">Your cart</h2>
        {loading && <span className="text-[11px] text-gray-400">updating…</span>}
      </div>
      {!items.length ? (
        <p className="text-xs text-gray-500">Empty. Ask Genie to add something.</p>
      ) : (
        <>
          <p className="truncate text-xs text-gray-500">From {cart.restaurant.name}</p>
          <ul className="space-y-1 text-sm">
            {items.map((i) => (
              <li key={i.dish_id} className="flex justify-between gap-2">
                <span className="min-w-0 text-gray-800">
                  <span className="text-gray-500">{i.quantity}×</span> {i.name}
                </span>
                <span className="shrink-0 text-gray-600">₹{i.line_total}</span>
              </li>
            ))}
          </ul>
          <div className="flex items-baseline justify-between border-t border-gray-100 pt-2">
            <span className="text-xs text-gray-500">Total · about {cart.eta_minutes} min</span>
            <span className="font-bold text-gray-900">₹{cart.total}</span>
          </div>
          {cart.warnings.map((w) => (
            <p key={w} className="rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800">
              {w}
            </p>
          ))}
          <Link
            to="/cart"
            onClick={onOpenCart}
            className="block rounded-full bg-orange-600 px-4 py-1.5 text-center text-sm font-medium text-white hover:bg-orange-700"
          >
            Review and place order
          </Link>
        </>
      )}
      {avoiding && <p className="text-[11px] text-gray-500">Also avoiding for this order: {avoiding}</p>}
    </div>
  );
}

// The slim live cart panel beside the chat on wide screens. On a phone, FloatingCartButton replaces it.
export default function CartPanel() {
  return (
    <aside className="hidden self-start rounded-2xl bg-white p-4 shadow-sm lg:sticky lg:top-20 lg:block">
      <CartContents />
    </aside>
  );
}
