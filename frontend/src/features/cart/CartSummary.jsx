import { useEffect, useState } from "react";
import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Notice from "../../components/ui/Notice.jsx";
import CartExtras from "./CartExtras.jsx";
import { useCart } from "./useCart.js";

// Total, delivery time, warnings, cutlery and notes, and Review order.
// A spending limit set in the chat still applies; the bill shows it.
export default function CartSummary({ cart, onEmpty, onReview, busy, error }) {
  const { change } = useCart();
  const [notes, setNotes] = useState(cart.notes);
  const [saving, setSaving] = useState(false);
  const [extrasError, setExtrasError] = useState(null);
  const avoiding = cart.extra_allergens.map((a) => a.replaceAll("_", " ")).join(", ");

  useEffect(() => setNotes(cart.notes), [cart.notes]); // e.g. cleared after an order

  async function save(body) {
    setSaving(true);
    setExtrasError(null);
    try {
      await change(body);
      return true;
    } catch (err) {
      setExtrasError(err.message);
      return false;
    } finally {
      setSaving(false);
    }
  }

  const saveNotes = () => (notes.trim() === cart.notes ? Promise.resolve(true) : save({ notes }));

  async function review() {
    if (await saveNotes()) onReview(); // the bill always includes the latest notes
  }

  return (
    <div className="space-y-4 rounded-2xl bg-white p-6 shadow-sm">
      <div className="flex items-baseline justify-between">
        <span className="text-gray-600">Total</span>
        <span className="text-2xl font-bold text-gray-900">₹{cart.total}</span>
      </div>
      <p className="text-sm text-gray-500">No delivery or other fees. Arrives in about {cart.eta_minutes} min.</p>
      {avoiding && <p className="text-sm text-gray-600">Also avoiding for this order: {avoiding}</p>}
      {cart.warnings.map((w) => (
        <Notice key={w} kind="warning">
          {w}
        </Notice>
      ))}
      <CartExtras
        cutlery={cart.cutlery}
        notes={notes}
        onCutlery={(value) => save({ cutlery: value })}
        onNotes={setNotes}
        onNotesDone={saveNotes}
        disabled={busy || saving}
        error={extrasError}
      />
      <ErrorMessage error={error} />
      <Button className="w-full" disabled={busy || saving || !cart.can_order} onClick={review}>
        {busy ? "Checking…" : "Review order"}
      </Button>
      {!cart.can_order && <p className="text-xs text-gray-500">Fix the warnings above before ordering.</p>}
      <Button variant="secondary" className="w-full" disabled={busy} onClick={onEmpty}>
        Empty cart
      </Button>
    </div>
  );
}
