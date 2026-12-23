import { useState } from "react";
import DishRow from "./DishRow.jsx";

// Under the menu, closed by default: the dishes this user can't order, greyed out with the reason and no
// Add button.
export default function UnavailableDishes({ dishes, cuisine }) {
  const [open, setOpen] = useState(false);
  if (!dishes.length) return null;
  return (
    <section className="mt-4 rounded-xl border border-gray-100 bg-gray-50">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-gray-600"
      >
        <span>Not available for you ({dishes.length})</span>
        <span className="text-gray-400">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <ul className="divide-y divide-gray-100 px-4">
          {dishes.map((d) => (
            <DishRow key={d.id} dish={d} cuisine={cuisine} />
          ))}
        </ul>
      )}
    </section>
  );
}
