import { usePastOrders } from "./usePastOrders.js";

// The text shown in the chat for a chip. The dish id is sent separately and never shown.
export const reorderText = (dish) => `Order ${dish.name} from ${dish.restaurant.name} again`;

// Up to three dishes from past orders. Tapping one asks Genie to add it to the cart.
export default function OrderAgainChips({ onReorder }) {
  const dishes = usePastOrders();
  if (!dishes.length) return null;
  return (
    <div className="mt-5">
      <p className="text-xs font-medium uppercase tracking-wide text-gray-400">Order again</p>
      <div className="mt-2 flex flex-wrap justify-center gap-2">
        {dishes.map((dish) => (
          <button
            key={dish.id}
            onClick={() => onReorder(dish)}
            title={reorderText(dish)}
            className="rounded-full border border-green-200 bg-green-50 px-3 py-1 text-sm text-green-800 hover:bg-green-100"
          >
            🔁 {dish.name} · {dish.restaurant.name}
          </button>
        ))}
      </div>
    </div>
  );
}
