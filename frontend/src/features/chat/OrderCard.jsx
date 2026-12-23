import { Link } from "react-router-dom";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import CancelOrderButton from "../orders/CancelOrderButton.jsx";
import OrderTimeline from "../orders/OrderTimeline.jsx";
import StatusBadge from "../orders/StatusBadge.jsx";
import { STATUS_INFO, isFinished } from "../orders/orderStatus.js";
import { useOrderTracking } from "../orders/useOrderTracking.js";

function Summary({ order, children }) {
  return (
    <div className="mt-2 rounded-xl border border-gray-200 bg-white p-4 text-sm shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-gray-900">🛵 {order.restaurant.name} · ₹{order.total}</p>
        <StatusBadge status={order.status} />
      </div>
      {children}
      <Link to={`/orders/${order.id}`} className="mt-3 block text-xs font-medium text-orange-700 hover:underline">
        Open order page →
      </Link>
    </div>
  );
}

// A status change seen while the chat was open, e.g. "🛵 Out for delivery · just now".
function ChangeLine({ change }) {
  if (!change) return null;
  const info = STATUS_INFO[change.status];
  return (
    <p role="status" className="mt-2 rounded-lg bg-orange-50 px-3 py-2 font-medium text-orange-800">
      {info?.icon} {info?.label ?? change.status} · just now
    </p>
  );
}

// The latest card of an order follows it live (the server's stream, or every 5 s if that fails).
function LiveOrderCard({ saved }) {
  const { order, cancel, cancelling, cancelError, change } = useOrderTracking(saved.id, saved);
  return (
    <Summary order={order}>
      <ChangeLine change={change} />
      {!isFinished(order.status) && (
        <p className="mt-1 font-medium text-orange-700">Arriving in about {order.minutes_left} min</p>
      )}
      <div className="mt-3">
        <OrderTimeline timeline={order.timeline} status={order.status} />
      </div>
      {order.can_cancel && (
        <div className="mt-3">
          <CancelOrderButton onCancel={cancel} cancelling={cancelling} />
        </div>
      )}
      <div className="mt-2">
        <ErrorMessage error={cancelError} />
      </div>
    </Summary>
  );
}

// An order Genie placed, cancelled or looked up. Older cards of the same order show what it was then.
export default function OrderCard({ order, live }) {
  if (live) return <LiveOrderCard saved={order} />;
  return (
    <Summary order={order}>
      <p className="mt-1 text-xs text-gray-400">As it was at this point in the chat.</p>
    </Summary>
  );
}
