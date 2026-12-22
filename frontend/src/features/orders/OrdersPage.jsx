import { Link } from "react-router-dom";
import { getOrders } from "../../api/orders.js";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import { useApi } from "../../hooks/useApi.js";
import OrderListItem from "./OrderListItem.jsx";

// "My orders": newest first, each with its status. Click one to track it.
export default function OrdersPage() {
  const { loading, data: orders, error } = useApi(getOrders);

  if (loading) return <Loading text="Loading your orders…" />;
  if (error) return <ErrorMessage error={error} />;

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="text-2xl font-bold text-gray-900">My orders</h1>
      {orders.length === 0 ? (
        <p className="mt-6 text-gray-600">
          No orders yet.{" "}
          <Link to="/" className="font-medium text-orange-600 hover:underline">
            Find something to eat
          </Link>
        </p>
      ) : (
        <ul className="mt-6 space-y-3">
          {orders.map((o) => (
            <OrderListItem key={o.id} order={o} />
          ))}
        </ul>
      )}
    </div>
  );
}
