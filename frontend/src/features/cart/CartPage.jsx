import { useState } from "react";
import { Link } from "react-router-dom";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import PreviewDialog from "../checkout/PreviewDialog.jsx";
import ReconfirmDialog from "../checkout/ReconfirmDialog.jsx";
import { useCheckout } from "../checkout/useCheckout.js";
import CartItemRow from "./CartItemRow.jsx";
import CartSummary from "./CartSummary.jsx";
import { useCart } from "./useCart.js";

function EmptyCart({ avoiding }) {
  return (
    <div className="mx-auto max-w-md rounded-2xl bg-white p-8 text-center shadow-sm">
      <div className="text-5xl">🛒</div>
      <h1 className="mt-3 text-xl font-bold text-gray-900">Your cart is empty</h1>
      {avoiding && <p className="mt-2 text-sm text-gray-500">Still avoiding for this order: {avoiding}</p>}
      <Link to="/" className="mt-5 inline-block rounded-lg bg-orange-600 px-5 py-2 font-medium text-white hover:bg-orange-700">
        Find food
      </Link>
    </div>
  );
}

// The cart: items on the left, total and warnings on the right, then the checkout dialogs.
export default function CartPage() {
  const { cart, loading, empty } = useCart();
  const checkout = useCheckout();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  if (!cart) return loading ? <Loading text="Loading your cart…" /> : <EmptyCart />;
  if (cart.items.length === 0) {
    return <EmptyCart avoiding={cart.extra_allergens.map((a) => a.replaceAll("_", " ")).join(", ")} />;
  }

  async function handleEmpty() {
    setBusy(true);
    setError(null);
    try {
      await empty();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const r = cart.restaurant;
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl bg-white p-6 shadow-sm lg:col-span-2">
        <h1 className="text-2xl font-bold text-gray-900">Your cart</h1>
        <p className="text-sm text-gray-500">
          From{" "}
          <Link to={`/restaurants/${r.id}`} className="font-medium text-orange-600 hover:underline">
            {r.name}
          </Link>{" "}
          · {r.cuisine} · {r.distance_km} km
        </p>
        <ul className="mt-2 divide-y divide-gray-100">
          {cart.items.map((item) => (
            <CartItemRow key={item.dish_id} item={item} cuisine={r.cuisine} />
          ))}
        </ul>
        <ErrorMessage error={error} />
      </section>
      <aside>
        <CartSummary
          cart={cart}
          onEmpty={handleEmpty}
          onReview={checkout.review}
          busy={busy || checkout.busy}
          error={checkout.step === "idle" ? checkout.error : null}
        />
      </aside>
      {checkout.step === "preview" && (
        <PreviewDialog
          preview={checkout.preview}
          busy={checkout.busy}
          error={checkout.error}
          onConfirm={checkout.confirm}
          onEdit={checkout.close}
        />
      )}
      {checkout.step === "reconfirm" && (
        <ReconfirmDialog
          total={checkout.preview.total}
          busy={checkout.busy}
          error={checkout.error}
          onConfirm={checkout.confirmAgain}
          onCancel={checkout.close}
        />
      )}
    </div>
  );
}
