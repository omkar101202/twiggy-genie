import { Link } from "react-router-dom";
import FoodImage from "../../components/ui/FoodImage.jsx";
import { restaurantPhoto } from "../../data/foodImages.js";
import { cuisineIcon } from "./cuisineIcon.js";

// A restaurant card for the home page grid, like a normal food app. Click to open the menu.
export default function RestaurantTile({ restaurant: r }) {
  const closed = !r.is_open;
  return (
    <Link
      to={`/restaurants/${r.id}`}
      className={`block overflow-hidden rounded-2xl bg-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-md ${
        closed ? "opacity-60 grayscale" : ""
      }`}
    >
      <div className="relative">
        <FoodImage src={restaurantPhoto(r)} alt={`${r.cuisine} food at ${r.name}`} icon={cuisineIcon(r.cuisine)} className="h-40 w-full" />
        {closed && (
          <span className="absolute bottom-2 left-2 rounded bg-gray-900/80 px-2 py-0.5 text-xs text-white">Closed now</span>
        )}
      </div>
      <div className="space-y-1 p-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="truncate font-semibold text-gray-900">{r.name}</h3>
          <span className="shrink-0 rounded bg-green-600 px-1.5 py-0.5 text-xs font-semibold text-white">★ {r.rating}</span>
        </div>
        <p className="truncate text-sm text-gray-500">
          {r.cuisine} · {"₹".repeat(r.price_band)}
        </p>
        <p className="text-sm text-gray-700">
          {r.eta_minutes ? `${r.eta_minutes} min · ` : ""}
          {r.distance_km} km
        </p>
        {r.dishes?.length > 0 && (
          <p className="truncate text-xs text-gray-400">{r.dishes.map((d) => d.name).join(", ")}</p>
        )}
      </div>
    </Link>
  );
}
