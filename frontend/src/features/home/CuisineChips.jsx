import { Link } from "react-router-dom";
import { cuisineIcon } from "../restaurants/cuisineIcon.js";

// One chip per cuisine in the feed. Tapping one opens the search for that cuisine.
export default function CuisineChips({ restaurants }) {
  const cuisines = [...new Set(restaurants.map((r) => r.cuisine))].sort();
  if (cuisines.length === 0) return null;
  return (
    <div className="flex gap-3 overflow-x-auto pb-2">
      {cuisines.map((c) => (
        <Link
          key={c}
          to={`/search?cuisine=${encodeURIComponent(c)}`}
          className="flex shrink-0 items-center gap-2 rounded-full border border-gray-200 bg-white px-4 py-2 text-sm text-gray-700 hover:border-orange-400 hover:text-orange-600"
        >
          <span>{cuisineIcon(c)}</span>
          {c}
        </Link>
      ))}
    </div>
  );
}
