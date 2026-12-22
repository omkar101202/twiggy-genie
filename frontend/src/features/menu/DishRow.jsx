import Badge from "../../components/ui/Badge.jsx";
import FoodImage from "../../components/ui/FoodImage.jsx";
import { dishPhoto, resized } from "../../data/foodImages.js";
import { cuisineIcon } from "../restaurants/cuisineIcon.js";

const VEG_LABEL = { veg: "Veg", egg: "Egg", nonveg: "Non-veg" };

// One dish: photo, name, price, details, and whether this user may order it (with the reason if not).
// action: optional control on the right, such as the Add button. subtitle: optional line under the name.
export default function DishRow({ dish, cuisine, action = null, subtitle = null }) {
  return (
    <li className="flex items-start gap-4 py-3">
      <FoodImage
        src={resized(dishPhoto(dish, cuisine), 160)}
        alt={dish.name}
        icon={cuisineIcon(cuisine)}
        iconClassName="text-2xl"
        className={`h-16 w-16 shrink-0 rounded-lg ${dish.allowed ? "" : "opacity-50 grayscale"}`}
      />
      <div className="flex-1">
        <p className="font-medium text-gray-900">{dish.name}</p>
        {subtitle && <p className="text-sm text-gray-600">{subtitle}</p>}
        <p className="text-xs text-gray-500">
          {VEG_LABEL[dish.veg_type]} · spice {dish.spice_level}/5 · ★ {dish.rating} · {dish.eta_minutes} min
          {dish.allergens.length > 0 && ` · contains ${dish.allergens.join(", ").replaceAll("_", " ")}`}
        </p>
        {!dish.allowed && <p className="mt-1 text-xs text-red-700">Blocked: {dish.blocked_reason}</p>}
      </div>
      <div className="flex flex-col items-end gap-2 text-right">
        <p className="font-semibold">₹{dish.price}</p>
        {dish.allowed ? <Badge color="green">OK for you</Badge> : <Badge color="red">Blocked</Badge>}
        {action}
      </div>
    </li>
  );
}
