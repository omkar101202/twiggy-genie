import { Link } from "react-router-dom";
import AddToCart from "../cart/AddToCart.jsx";
import DishRow from "../menu/DishRow.jsx";

// The dishes Genie mentioned, as cards built by the server from the database (never from Genie's text).
// Add goes through the normal cart, so every rule is checked again.
export default function DishCards({ dishes }) {
  if (!dishes?.length) return null;
  return (
    <ul className="mt-2 divide-y divide-gray-100 rounded-2xl bg-white px-4 shadow-sm">
      {dishes.map((d) => (
        <DishRow
          key={d.id}
          dish={d}
          cuisine={d.restaurant.cuisine}
          subtitle={
            <Link to={`/restaurants/${d.restaurant.id}`} className="hover:text-orange-600 hover:underline">
              {d.restaurant.name}
            </Link>
          }
          action={<AddToCart dish={d} />}
        />
      ))}
    </ul>
  );
}
