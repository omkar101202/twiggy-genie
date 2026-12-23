import Button from "../../components/ui/Button.jsx";
import Notice from "../../components/ui/Notice.jsx";

// The bill Genie prepared, inside the chat. Confirm places it, but only while it is the current preview:
// the server checks that again, and an old card's Confirm only shows a new bill.
export default function PreviewCard({ preview: p, current, busy, onConfirm, onEdit }) {
  return (
    <div className={`mt-2 rounded-xl border bg-white p-4 text-sm shadow-sm ${current ? "border-orange-200" : "border-gray-200 opacity-70"}`}>
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-gray-900">🧾 Your bill · {p.restaurant.name}</p>
        {p.level === 2 && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">Confirm once more</span>}
      </div>
      <ul className="mt-2 space-y-1 text-gray-700">
        {p.items.map((i) => (
          <li key={i.dish_id} className="flex justify-between gap-4">
            <span>
              {i.quantity} × {i.name}
            </span>
            <span>₹{i.line_total}</span>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex justify-between border-t pt-2 font-semibold text-gray-900">
        <span>Total (no fees)</span>
        <span>₹{p.total}</span>
      </div>
      <p className="mt-2 text-gray-600">
        Delivering to {p.address}, {p.city} · about {p.eta_minutes} min
      </p>
      {p.max_total && <p className="mt-1 text-gray-600">Your limit for this order: ₹{p.max_total}</p>}
      {p.warnings?.length > 0 && (
        <div className="mt-2 space-y-2">
          {p.warnings.map((w) => (
            <Notice key={w} kind="warning">
              {w}
            </Notice>
          ))}
        </div>
      )}
      {current ? (
        <>
          <div className="mt-3 flex gap-2">
            <Button variant="secondary" onClick={onEdit} disabled={busy} className="flex-1">
              Edit
            </Button>
            <Button onClick={onConfirm} disabled={busy} className="flex-1">
              {busy ? "Placing…" : `Confirm · ₹${p.total}`}
            </Button>
          </div>
          <p className="mt-2 text-xs text-gray-400">
            Valid for {p.valid_minutes} minutes. You can also reply “yes” or “haan”.
          </p>
        </>
      ) : (
        <p className="mt-2 text-xs text-gray-400">Out of date: this bill can no longer be confirmed.</p>
      )}
    </div>
  );
}
