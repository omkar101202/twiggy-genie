import { useEffect, useState } from "react";
import { useCart } from "../cart/useCart.js";
import { CartContents } from "./CartPanel.jsx";

// Below the lg width, the live cart is a round floating button with the item count. Tapping it opens the
// same live cart in a sheet from the bottom. Closes with ✕, Escape or a tap outside.
// On a phone (under 768px) it sits just above the chat's input box (its parent there), so it moves with it
// when the keyboard opens; from 768px up it is fixed to the window as before.
export default function FloatingCartButton() {
  const { cart } = useCart();
  const [open, setOpen] = useState(false);
  const count = cart?.item_count ?? 0;

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="lg:hidden">
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`Open your cart, ${count} ${count === 1 ? "item" : "items"}`}
        className="fixed bottom-20 right-4 z-30 flex h-14 w-14 items-center justify-center rounded-full bg-orange-600 text-2xl text-white shadow-lg hover:bg-orange-700 max-md:absolute max-md:bottom-full max-md:right-3 max-md:mb-2 max-md:h-12 max-md:w-12 max-md:text-xl"
      >
        🛒
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 min-w-[1.25rem] rounded-full bg-white px-1 text-center text-xs font-bold leading-5 text-orange-700 shadow">
            {count}
          </span>
        )}
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-end bg-black/40" onClick={() => setOpen(false)} role="dialog" aria-modal="true" aria-label="Your cart">
          <div className="max-h-[75vh] w-full overflow-y-auto rounded-t-2xl bg-white p-4 pb-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
            <div className="mb-2 flex justify-end">
              <button type="button" onClick={() => setOpen(false)} aria-label="Close the cart" className="px-2 text-gray-400 hover:text-gray-600">
                ✕
              </button>
            </div>
            <CartContents onOpenCart={() => setOpen(false)} />
          </div>
        </div>
      )}
    </div>
  );
}
