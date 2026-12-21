import Button from "../../components/ui/Button.jsx";
import Notice from "../../components/ui/Notice.jsx";

// Total, delivery time, warnings and the order button (ordering arrives in the next step).
export default function CartSummary({ cart, onEmpty, busy }) {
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
      <Button className="w-full" disabled title="Ordering comes in the next step">
        Place order (coming soon)
      </Button>
      <Button variant="secondary" className="w-full" disabled={busy} onClick={onEmpty}>
        Empty cart
      </Button>
    </div>
  );
}
