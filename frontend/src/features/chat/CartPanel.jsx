import { Link } from "react-router-dom";
import Notice from "../../components/ui/Notice.jsx";
import { useCart } from "../cart/useCart.js";

// The real cart from GET /api/cart, reloaded after every cart tool Genie runs.
export default function CartPanel() {
  const { cart, loading } = useCart();
  const items = cart?.items ?? [];
  const avoiding = (cart?.extra_allergens ?? []).map((a) => a.replaceAll("_", " ")).join(", ");

  return (
    <aside className="space-y-3 rounded-2xl bg-white p-5 shadow-sm lg:sticky lg:top-20">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-gray-900">Your cart</h2>
        {loading && <span className="text-xs text-gray-400">updating…</span>}
      </div>
      {!items.length ? (
        <p className="text-sm text-gray-500">Empty. Ask Genie to add something.</p>
      ) : (
        <>
          <p className="text-sm text-gray-500">From {cart.restaurant.name}</p>
          <ul className="divide-y divide-gray-100 text-sm">
            {items.map((i) => (
              <li key={i.dish_id} className="flex justify-between gap-2 py-2">
                <span className="text-gray-800">
                  {i.quantity} × {i.name}
                </span>
                <span className="shrink-0 text-gray-600">₹{i.line_total}</span>
              </li>
            ))}
          </ul>
          <div className="flex items-baseline justify-between border-t border-gray-100 pt-2">
            <span className="text-gray-600">Total</span>
            <span className="text-lg font-bold text-gray-900">₹{cart.total}</span>
          </div>
          <p className="text-xs text-gray-500">No fees. Arrives in about {cart.eta_minutes} min.</p>
          {cart.warnings.map((w) => (
            <Notice key={w} kind="warning">
              {w}
            </Notice>
          ))}
          <Link
            to="/cart"
            className="block rounded-lg bg-orange-600 px-4 py-2 text-center font-medium text-white hover:bg-orange-700"
          >
            Review and place order
          </Link>
        </>
      )}
      {avoiding && <p className="text-xs text-gray-500">Also avoiding for this order: {avoiding}</p>}
    </aside>
  );
}
