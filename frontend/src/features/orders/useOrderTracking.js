import { useCallback, useEffect, useRef, useState } from "react";
import { cancelOrder, getOrder, orderStreamUrl } from "../../api/orders.js";
import { isFinished } from "./orderStatus.js";

const POLL_MS = 5000;
const MAX_STREAM_FAILURES = 3; // in a row, without a single update: then polling takes over

// Follows one order live.
// - First choice: the server's live stream (GET /api/orders/:id/stream), which sends the order whenever
//   it changes. The server closes it every few minutes and the browser opens a new one by itself.
// - Fallback: if the stream can't be used (old browser, proxy, server error), it asks every 5 seconds.
// Both stop when the order is DELIVERED or CANCELLED, and pause while the browser tab is hidden (they
// refresh at once when the tab returns). `initial` (optional) is the order already on screen.
// `change` is the latest status change seen while watching ({status, at}), for a "just now" line.
export function useOrderTracking(id, initial = null) {
  const [order, setOrder] = useState(initial);
  const [error, setError] = useState(null);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState(null);
  const [change, setChange] = useState(null);
  const [polling, setPolling] = useState(typeof EventSource === "undefined");
  // null until the first fresh read: a change that happened before the card was opened (e.g. while
  // you were on another page) is not "just now".
  const lastStatus = useRef(null);

  const show = useCallback((o) => {
    if (lastStatus.current && o.status !== lastStatus.current) setChange({ status: o.status, at: Date.now() });
    lastStatus.current = o.status;
    setOrder(o);
    setError(null);
  }, []);

  const refresh = useCallback(() => getOrder(id).then(show).catch(setError), [id, show]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const loaded = order !== null;
  const finished = loaded && isFinished(order.status);

  // The live stream. Restarts only when the order first loads or finishes, not on every update.
  useEffect(() => {
    if (!loaded || finished || polling) return undefined;
    let source = null;
    let failures = 0;
    const open = () => {
      if (source || document.hidden) return;
      source = new EventSource(orderStreamUrl(id));
      source.addEventListener("status", (e) => {
        failures = 0;
        show(JSON.parse(e.data));
      });
      source.addEventListener("end", () => close());
      source.addEventListener("error", (e) => {
        // our own "error" event (has data) or the connection failing (no data)
        if (e.data || source.readyState === EventSource.CLOSED || ++failures >= MAX_STREAM_FAILURES) {
          close();
          setPolling(true);
        }
      });
    };
    const close = () => {
      source?.close();
      source = null;
    };
    const onVisibility = () => {
      if (document.hidden) close();
      else {
        refresh();
        open();
      }
    };
    open();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      close();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [id, loaded, finished, polling, refresh, show]);

  // The fallback: asking every 5 seconds.
  useEffect(() => {
    if (!loaded || finished || !polling) return undefined;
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
  }, [loaded, finished, polling, refresh]);

  async function cancel() {
    setCancelling(true);
    setCancelError(null);
    try {
      show(await cancelOrder(id)); // the server returns the order, now CANCELLED
      return true;
    } catch (e) {
      setCancelError(e);
      refresh(); // e.g. it moved to PREPARING meanwhile
      return false;
    } finally {
      setCancelling(false);
    }
  }

  return { order, error, cancel, cancelling, cancelError, change, live: !polling };
}
