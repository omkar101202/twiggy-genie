import { useState } from "react";
import FoodImage from "../../components/ui/FoodImage.jsx";
import { dishPhoto, resized } from "../../data/foodImages.js";
import { cuisineIcon } from "../restaurants/cuisineIcon.js";
import QuantityControl from "./QuantityControl.jsx";
import { useCart } from "./useCart.js";

// One cart line: photo, name, price, – n +, Remove. A dish that is no longer safe shows why,
// and can only be lowered or removed.
export default function CartItemRow({ item, cuisine }) {
  const { change } = useCart();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function setQuantity(quantity) {
    setBusy(true);
    setError(null);
    try {
      await change({ dish_id: item.dish_id, quantity, mode: "set" });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex items-start gap-4 py-4">
      <FoodImage
        src={resized(dishPhoto(item, cuisine), 160)}
        alt={item.name}
        icon={cuisineIcon(cuisine)}
        iconClassName="text-2xl"
        className={`h-16 w-16 shrink-0 rounded-lg ${item.allowed ? "" : "opacity-50 grayscale"}`}
      />
      <div className="flex-1">
        <p className="font-medium text-gray-900">{item.name}</p>
        <p className="text-sm text-gray-500">₹{item.price} each</p>
        {!item.allowed && <p className="mt-1 text-xs text-red-700">Can't be ordered: {item.blocked_reason}</p>}
        {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
      </div>
      <div className="flex flex-col items-end gap-2">
        <QuantityControl quantity={item.quantity} busy={busy} canIncrease={item.allowed} onChange={setQuantity} />
        <p className="font-semibold">₹{item.line_total}</p>
        <button type="button" disabled={busy} onClick={() => setQuantity(0)} className="text-xs text-gray-500 hover:text-red-700">
          Remove
        </button>
      </div>
    </li>
  );
}
