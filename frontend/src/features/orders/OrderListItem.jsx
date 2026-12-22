import { Link } from "react-router-dom";
import StatusBadge from "./StatusBadge.jsx";

// One row on "My orders": restaurant, when, what, total and status.
export default function OrderListItem({ order }) {
  const placed = new Date(order.placed_at);
  const summary = order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ");
  return (
    <li>
      <Link
        to={`/orders/${order.id}`}
        className="block rounded-xl bg-white p-4 shadow-sm ring-1 ring-gray-100 transition hover:shadow-md"
      >
        <div className="flex items-center justify-between gap-3">
          <span className="font-semibold text-gray-900">{order.restaurant.name}</span>
          <StatusBadge status={order.status} />
        </div>
        <p className="mt-1 truncate text-sm text-gray-600">{summary}</p>
        <div className="mt-2 flex justify-between text-xs text-gray-500">
          <span>
            {placed.toLocaleDateString([], { day: "numeric", month: "short" })},{" "}
            {placed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          </span>
          <span className="font-medium text-gray-800">₹{order.total}</span>
        </div>
      </Link>
    </li>
  );
}
