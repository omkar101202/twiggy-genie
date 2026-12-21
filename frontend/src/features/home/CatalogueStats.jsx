const fmt = (n) => n.toLocaleString("en-IN");

export default function CatalogueStats({ restaurants, dishes }) {
  return (
    <p className="text-lg text-gray-800">
      <strong>{fmt(restaurants)}</strong> restaurants · <strong>{fmt(dishes)}</strong> dishes
    </p>
  );
}
