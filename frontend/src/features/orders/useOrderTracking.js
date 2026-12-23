import { useCallback, useEffect, useState } from "react";
import { cancelOrder, getOrder } from "../../api/orders.js";
import { isFinished } from "./orderStatus.js";

const POLL_MS = 5000;

// Loads one order and refreshes it every 5 seconds. Polling stops when the order is DELIVERED or
// CANCELLED, and pauses while the browser tab is hidden (it refreshes at once when the tab returns).
// `initial` (optional) is a copy of the order already on screen, shown until the first refresh.
export function useOrderTracking(id, initial = null) {
  const [order, setOrder] = useState(initial);
  const [error, setError] = useState(null);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState(null);

  const refresh = useCallback(
    () =>
      getOrder(id)
        .then((o) => {
          setOrder(o);
          setError(null);
        })
        .catch(setError),
    [id],
  );

  useEffect(() => {
    refresh();
  }, [refresh]);

  const loaded = order !== null;
  const finished = loaded && isFinished(order.status);

  // Restarts only when the order first loads or finishes, not on every refresh.
  useEffect(() => {
    if (!loaded || finished) return undefined;
    let timer = null;
    const start = () => {
      if (timer === null && !document.hidden) timer = setInterval(refresh, POLL_MS);
    };
    const stop = () => {
      clearInterval(timer);
      timer = null;
    };
    const onVisibility = () => {
      if (document.hidden) stop();
      else {
        refresh();
        start();
      }
    };
    start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [loaded, finished, refresh]);

  async function cancel() {
    setCancelling(true);
    setCancelError(null);
    try {
      setOrder(await cancelOrder(id)); // the server returns the order, now CANCELLED
      return true;
    } catch (e) {
      setCancelError(e);
      refresh(); // e.g. it moved to PREPARING meanwhile
      return false;
    } finally {
      setCancelling(false);
    }
  }

  return { order, error, cancel, cancelling, cancelError };
}
