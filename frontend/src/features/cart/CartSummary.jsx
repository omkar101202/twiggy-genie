import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Notice from "../../components/ui/Notice.jsx";
import TextField from "../../components/ui/TextField.jsx";

// Total, delivery time, warnings, an optional spending limit, and Review order.
export default function CartSummary({ cart, onEmpty, onReview, busy, error }) {
  const [limit, setLimit] = useState("");
  const avoiding = cart.extra_allergens.map((a) => a.replaceAll("_", " ")).join(", ");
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
      <TextField
        label={`Spending limit for this order (₹, optional)${cart.max_total ? ` · now ₹${cart.max_total}` : ""}`}
        type="number"
        min="1"
        value={limit}
        onChange={setLimit}
        placeholder="e.g. 500"
      />
      <ErrorMessage error={error} />
      <Button className="w-full" disabled={busy || !cart.can_order} onClick={() => onReview(limit ? Number(limit) : undefined)}>
        {busy ? "Checking…" : "Review order"}
      </Button>
      {!cart.can_order && <p className="text-xs text-gray-500">Fix the warnings above before ordering.</p>}
      <Button variant="secondary" className="w-full" disabled={busy} onClick={onEmpty}>
        Empty cart
      </Button>
    </div>
  );
}
