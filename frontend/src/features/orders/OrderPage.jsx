import { Link, useParams } from "react-router-dom";
import Card from "../../components/ui/Card.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import CancelOrderButton from "./CancelOrderButton.jsx";
import CutleryAndNotes from "./CutleryAndNotes.jsx";
import DeliveryMap from "./DeliveryMap.jsx";
import OrderItems from "./OrderItems.jsx";
import OrderTimeline from "./OrderTimeline.jsx";
import StatusBadge from "./StatusBadge.jsx";
import { STATUS_INFO, isFinished, timeOf } from "./orderStatus.js";
import { useOrderTracking } from "./useOrderTracking.js";

// One order with its live status. Refreshes every 5 seconds until delivered or cancelled.
export default function OrderPage() {
  const { id } = useParams();
  const { order, error, cancel, cancelling, cancelError } = useOrderTracking(id);

  if (!order && error) return <ErrorMessage error={error} />;
  if (!order) return <Loading text="Loading your order…" />;

  const info = STATUS_INFO[order.status];
  return (
    <Card className="max-w-lg">
      {order.demo_mode && (
        <p className="mb-4 rounded-lg bg-yellow-50 px-3 py-2 text-center text-xs font-medium text-yellow-800">
          Demo mode: delivery sped up
        </p>
      )}
      <div className="text-center">
        <div className="text-5xl">{info.icon}</div>
        <h1 className="mt-2 text-2xl font-bold text-gray-900">{info.label}</h1>
        <p className="text-sm text-gray-500">
          {order.restaurant.name} · placed at {timeOf(order.placed_at)}
        </p>
        {!isFinished(order.status) && (
          <p className="mt-2 text-sm font-medium text-orange-700">
            Arriving in about {order.minutes_left} min
          </p>
        )}
      </div>

      {order.status !== "CANCELLED" && (
        <div className="mt-5">
          <DeliveryMap order={order} />
        </div>
      )}

      <div className="mt-6">
        <OrderTimeline timeline={order.timeline} status={order.status} />
      </div>

      {order.can_cancel && (
        <div className="mt-6">
          <CancelOrderButton onCancel={cancel} cancelling={cancelling} />
        </div>
      )}
      <div className="mt-3">
        <ErrorMessage error={cancelError} />
      </div>

      <div className="mt-6">
        <OrderItems order={order} />
      </div>
      <CutleryAndNotes cutlery={order.cutlery} notes={order.notes} className="mt-4" />
      <p className="mt-4 text-sm text-gray-600">
        Delivering to {order.address}, {order.city}. <StatusBadge status={order.status} />
      </p>
      <p className="mt-1 text-xs text-gray-400">Order number {order.id}</p>
      {error && <p className="mt-2 text-xs text-gray-400">Couldn't refresh just now; will try again.</p>}

      <div className="mt-6 flex gap-3">
        <Link to="/orders" className="flex-1 rounded-lg border border-gray-300 py-2 text-center font-medium text-gray-700 hover:bg-gray-50">
          My orders
        </Link>
        <Link to="/" className="flex-1 rounded-lg bg-orange-600 py-2 text-center font-medium text-white hover:bg-orange-700">
          Back to restaurants
        </Link>
      </div>
    </Card>
  );
}
