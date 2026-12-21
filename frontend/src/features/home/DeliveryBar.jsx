import { Link } from "react-router-dom";

// "Delivering to ..." with the diet and allergens the results respect.
export default function DeliveryBar({ profile: p }) {
  const avoiding = p.allergens.length ? `avoiding ${p.allergens.join(", ").replaceAll("_", " ")}` : "no allergens";
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <p className="text-gray-700">
        Delivering to <span className="font-semibold">{p.address}, {p.city}</span>
      </p>
      <p className="text-sm text-gray-500">
        {p.diet} · {avoiding} ·{" "}
        <Link to="/profile" className="text-orange-600 hover:underline">
          Edit
        </Link>
      </p>
    </div>
  );
}
