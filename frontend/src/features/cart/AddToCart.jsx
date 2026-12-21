import { useState } from "react";
import QuantityControl from "./QuantityControl.jsx";
import { useCart } from "./useCart.js";

// On a menu row: "Add" for a safe dish, then – n +. A blocked dish gets no Add button,
// but if it is already in the cart it can still be lowered or removed.
export default function AddToCart({ dish }) {
  const { quantityOf, change } = useCart();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const quantity = quantityOf(dish.id);

  async function run(body) {
    setBusy(true);
    setError(null);
    try {
      await change(body);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  let control = null;
  if (quantity > 0) {
    control = (
      <QuantityControl
        quantity={quantity}
        busy={busy}
        canIncrease={dish.allowed}
        onChange={(q) => run({ dish_id: dish.id, quantity: q, mode: "set" })}
      />
    );
  } else if (dish.allowed) {
    control = (
      <button
        type="button"
        disabled={busy}
        onClick={() => run({ dish_id: dish.id })}
        className="h-8 rounded-lg border border-orange-300 bg-white px-5 text-sm font-bold text-orange-700 hover:bg-orange-50 disabled:opacity-50"
      >
        ADD
      </button>
    );
  }

  return (
    <div className="flex flex-col items-end gap-1">
      {control}
      {error && <p className="max-w-48 text-right text-xs text-red-700">{error}</p>}
    </div>
  );
}
