import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getOrders, placeOrder, previewOrder } from "../../api/orders.js";
import { useCart } from "../cart/useCart.js";

// The checkout steps: idle -> preview (Confirm / Edit) -> [reconfirm above Rs 2,000] -> order page.
// Every check happens on the server; this only follows its answers.
export function useCheckout() {
  const navigate = useNavigate();
  const { refresh } = useCart();
  const [step, setStep] = useState("idle"); // idle | preview | reconfirm
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const showOrder = useCallback(
    async (order) => {
      await refresh(); // the cart is empty after an order
      navigate(`/orders/${order.id}`, { replace: true });
    },
    [navigate, refresh],
  );

  const run = useCallback(async (work) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }, []);

  // maxTotal is optional; leaving it out keeps the cart's current limit.
  const review = useCallback(
    (maxTotal) =>
      run(async () => {
        try {
          setPreview(await previewOrder(maxTotal));
          setStep("preview");
        } catch (err) {
          refresh(); // a refused limit is still saved on the cart
          throw err;
        }
      }),
    [run, refresh],
  );

  const confirm = useCallback(
    () =>
      run(async () => {
        try {
          await showOrder(await placeOrder(preview.confirmation_id));
        } catch (err) {
          if (err.code === "RECONFIRMATION_REQUIRED") {
            setStep("reconfirm");
            return;
          }
          if (err.code === "CONFIRMATION_STALE" || err.code === "CONFIRMATION_EXPIRED") {
            // Nothing was ordered. Go back to the cart so the user reviews the current order again.
            setStep("idle");
            setPreview(null);
            await refresh();
            throw new Error(
              err.code === "CONFIRMATION_EXPIRED"
                ? "That confirmation expired after 10 minutes. Nothing was ordered. Please review your order again."
                : "Your cart changed after the review. Nothing was ordered. Please review your order again.",
            );
          }
          if (err.code === "CONFIRMATION_USED") {
            // A second click lost the race: show the order the first one placed.
            const [latest] = await getOrders();
            if (latest) return showOrder(latest);
          }
          throw err;
        }
      }),
    [run, preview, showOrder],
  );

  // Above Rs 2,000: the user said yes again, so get a level-2 id from a new preview and place with it.
  const confirmAgain = useCallback(
    () =>
      run(async () => {
        const second = await previewOrder();
        setPreview(second);
        await showOrder(await placeOrder(second.confirmation_id));
      }),
    [run, showOrder],
  );

  const close = useCallback(() => {
    setStep("idle");
    setPreview(null);
    setError(null);
  }, []);

  return { step, preview, busy, error, review, confirm, confirmAgain, close };
}
