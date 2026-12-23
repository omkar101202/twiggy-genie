import FoodImage from "../../components/ui/FoodImage.jsx";
import { dishPhoto, resized } from "../../data/foodImages.js";
import { cuisineIcon } from "../restaurants/cuisineIcon.js";

const VEG_LABEL = { veg: "Veg", egg: "Egg", nonveg: "Non-veg" };

// One dish: photo, name, price and details. A dish this user can't order is greyed out with its reason
// ("contains peanut") and never gets an action.
// action: optional control on the right, such as the Add button. subtitle: optional line under the name.
export default function DishRow({ dish, cuisine, action = null, subtitle = null }) {
  const blocked = !dish.allowed;
  return (
    <li className={`flex items-start gap-4 py-3 ${blocked ? "opacity-60" : ""}`}>
      <FoodImage
        src={resized(dishPhoto(dish, cuisine), 160)}
        alt={dish.name}
        icon={cuisineIcon(cuisine)}
        iconClassName="text-2xl"
        className={`h-16 w-16 shrink-0 rounded-lg ${blocked ? "grayscale" : ""}`}
      />
      <div className="min-w-0 flex-1">
        <p className={`font-medium ${blocked ? "text-gray-500" : "text-gray-900"}`}>{dish.name}</p>
        {subtitle && <p className="text-sm text-gray-600">{subtitle}</p>}
        <p className="text-xs text-gray-500">
          {VEG_LABEL[dish.veg_type]} · spice {dish.spice_level}/5 · ★ {dish.rating} · {dish.eta_minutes} min
          {dish.allergens.length > 0 && ` · contains ${dish.allergens.join(", ").replaceAll("_", " ")}`}
        </p>
        {blocked && <p className="mt-1 text-xs font-medium text-gray-600">Not for you: {dish.blocked_reason}</p>}
      </div>
      <div className="flex flex-col items-end gap-2 text-right">
        <p className={`font-semibold ${blocked ? "text-gray-500" : ""}`}>₹{dish.price}</p>
        {!blocked && action}
      </div>
    </li>
  );
}
