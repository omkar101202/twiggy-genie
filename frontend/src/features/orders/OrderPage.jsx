import { useCallback } from "react";
import { Link, useParams } from "react-router-dom";
import { getOrder } from "../../api/orders.js";
import Card from "../../components/ui/Card.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import { useApi } from "../../hooks/useApi.js";

// One placed order: what was ordered, the total, where it goes and when. Live tracking comes in step 7.
export default function OrderPage() {
  const { id } = useParams();
  const load = useCallback(() => getOrder(id), [id]);
  const { loading, data: order, error } = useApi(load);

  if (loading) return <Loading text="Loading your order…" />;
  if (error) return <ErrorMessage error={error} />;

  const placed = new Date(order.placed_at);
  return (
    <Card className="max-w-lg">
      <div className="text-center">
        <div className="text-5xl">✅</div>
        <h1 className="mt-2 text-2xl font-bold text-gray-900">Order placed</h1>
        <p className="text-sm text-gray-500">
          {order.restaurant.name} · placed at {placed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
        </p>
      </div>
      <ul className="mt-6 space-y-1 text-sm">
        {order.items.map((i) => (
          <li key={i.dish_id} className="flex justify-between gap-4">
            <span>
              {i.quantity} × {i.name}
            </span>
            <span>₹{i.line_total}</span>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex justify-between border-t pt-2 font-semibold">
        <span>Total paid (no fees)</span>
        <span>₹{order.total}</span>
      </div>
      <p className="mt-4 text-sm text-gray-600">
        Delivering to {order.address}, {order.city} in about {order.eta_minutes} min.
      </p>
      <p className="mt-1 text-xs text-gray-400">Order number {order.id}</p>
      <Link to="/" className="mt-6 block rounded-lg bg-orange-600 py-2 text-center font-medium text-white hover:bg-orange-700">
        Back to restaurants
      </Link>
    </Card>
  );
}
