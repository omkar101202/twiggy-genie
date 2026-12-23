import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { isFinished, STATUS_INFO } from "./orderStatus.js";
import { useActiveOrders } from "./useActiveOrders.js";
import { useOrderTracking } from "./useOrderTracking.js";

const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"];
const SAYING = {
  PLACED: (r) => `Order placed at ${r}`,
  ACCEPTED: (r) => `${r} accepted your order`,
  PREPARING: (r) => `Preparing your order from ${r}`,
  OUT_FOR_DELIVERY: (r) => `Your order from ${r} is on the way`,
};

// The newest active order, followed live (stream first, polling as the fallback).
function Bar({ initial, more, onFinished }) {
  const { order } = useOrderTracking(initial.id, initial);
  const current = order ?? initial;
  const finished = isFinished(current.status);

  useEffect(() => {
    if (finished) onFinished(); // look again: it may hide, or show the next active order
  }, [finished, onFinished]);

  if (finished) return null;
  const name = current.restaurant?.name ?? "the restaurant";
  const text = (SAYING[current.status] ?? (() => STATUS_INFO[current.status]?.label ?? "Your order"))(name);
  const step = Math.max(0, STAGES.indexOf(current.status));
  return (
    <>
    {/* Room under the footer for the bar, only while it shows, so it never covers the page's end. */}
    <div className="h-24 bg-white" aria-hidden />
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-20 px-3 pb-3">
      <div className="pointer-events-auto mx-auto flex max-w-xl items-center gap-3 rounded-2xl border border-orange-100 bg-white p-2.5 pr-3 shadow-[0_8px_30px_rgba(0,0,0,0.12)]">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-orange-50 text-xl" aria-hidden>
          {STATUS_INFO[current.status]?.icon ?? "🛵"}
        </span>
        <div className="min-w-0 flex-1">
          <Link to={`/orders/${current.id}`} className="block truncate text-sm font-semibold text-gray-900 hover:text-orange-700">
            {text}
          </Link>
          <div className="mt-1.5 flex gap-1" aria-label={`Step ${step + 1} of ${STAGES.length}`}>
            {STAGES.map((s, i) => (
              <span key={s} className={`h-1 flex-1 rounded-full ${i <= step ? "bg-orange-500" : "bg-gray-200"}`} />
            ))}
          </div>
          <p className="mt-1 text-xs text-gray-500">
            {current.minutes_left > 0 ? `Arriving in about ${current.minutes_left} min` : "Arriving any moment"}
            {more > 0 && " · "}
            {more > 0 && (
              <Link to="/orders" className="font-medium text-orange-600 hover:underline">
                +{more} more
              </Link>
            )}
          </p>
        </div>
        <Link
          to={`/orders/${current.id}`}
          className="shrink-0 rounded-full bg-orange-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-orange-700"
        >
          Track
        </Link>
      </div>
    </div>
    </>
  );
}

// A slim bar at the bottom of every page except the order page while an order is on its way:
// "Preparing your order from Tiffin Junction · 12 min". With more than one active order it shows the
// newest and "+N more" (My orders). It disappears once the order is delivered or cancelled.
export default function ActiveOrderBar() {
  const { pathname } = useLocation();
  const { active, reload } = useActiveOrders();
  if (!active.length || /^\/orders\/[^/]+/.test(pathname)) return null;
  const [newest, ...rest] = active;
  return <Bar key={newest.id} initial={newest} more={rest.length} onFinished={reload} />;
}
