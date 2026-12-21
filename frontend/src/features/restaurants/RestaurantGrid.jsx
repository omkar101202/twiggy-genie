import RestaurantTile from "./RestaurantTile.jsx";

export default function RestaurantGrid({ restaurants }) {
  return (
    <ul className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {restaurants.map((r) => (
        <li key={r.id}>
          <RestaurantTile restaurant={r} />
        </li>
      ))}
    </ul>
  );
}
