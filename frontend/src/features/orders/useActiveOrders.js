import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { getOrders } from "../../api/orders.js";
import { isFinished } from "./orderStatus.js";

export const ORDERS_CHANGED = "twiggy:orders-changed";

// Tell the active order bar to look again (an order was just placed or cancelled somewhere on the page).
export const ordersChanged = () => window.dispatchEvent(new Event(ORDERS_CHANGED));

// The user's orders that aren't DELIVERED or CANCELLED, newest first (GET /api/orders is newest first).
// Reloads when the page changes, when an order is placed or cancelled (ordersChanged), and when the tab
// comes back. The newest one is followed live by the bar itself (useOrderTracking).
export function useActiveOrders() {
  const { pathname } = useLocation();
  const [active, setActive] = useState([]);

  const reload = useCallback(() => {
    getOrders()
      .then((orders) => setActive((orders ?? []).filter((o) => !isFinished(o.status))))
      .catch(() => {}); // the bar is extra: if this fails, it just doesn't show
  }, []);

  useEffect(() => reload(), [reload, pathname]);

  useEffect(() => {
    const onVisible = () => !document.hidden && reload();
    window.addEventListener(ORDERS_CHANGED, reload);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener(ORDERS_CHANGED, reload);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [reload]);

  return { active, reload };
}
