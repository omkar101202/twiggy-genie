import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Modal from "../../components/ui/Modal.jsx";
import Notice from "../../components/ui/Notice.jsx";
import CutleryAndNotes from "../orders/CutleryAndNotes.jsx";

// Exactly what will be ordered and paid, with Confirm and Edit. Nothing is ordered until Confirm.
export default function PreviewDialog({ preview: p, busy, error, onConfirm, onEdit }) {
  return (
    <Modal
      title="Confirm your order"
      actions={
        <>
          <Button variant="secondary" onClick={onEdit} disabled={busy}>
            Edit
          </Button>
          <Button onClick={onConfirm} disabled={busy}>
            {busy ? "Placing…" : `Confirm · ₹${p.total}`}
          </Button>
        </>
      }
    >
      <p className="font-medium text-gray-900">{p.restaurant.name}</p>
      <ul className="mt-2 space-y-1">
        {p.items.map((i) => (
          <li key={i.dish_id} className="flex justify-between gap-4">
            <span>
              {i.quantity} × {i.name}
            </span>
            <span>₹{i.line_total}</span>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex justify-between border-t pt-2 font-semibold text-gray-900">
        <span>Total (no fees)</span>
        <span>₹{p.total}</span>
      </div>
      <p className="mt-2">
        Delivering to {p.address}, {p.city} · about {p.eta_minutes} min
      </p>
      {p.max_total && <p className="mt-1">Your limit for this order: ₹{p.max_total}</p>}
      <CutleryAndNotes cutlery={p.cutlery} notes={p.notes} className="mt-2" />
      {p.needs_reconfirmation && (
        <p className="mt-1 text-amber-700">This order is above ₹2,000, so you'll be asked to confirm twice.</p>
      )}
      <div className="mt-2 space-y-2">
        {p.warnings.map((w) => (
          <Notice key={w} kind="warning">
            {w}
          </Notice>
        ))}
      </div>
      <p className="mt-2 text-xs text-gray-400">This confirmation is valid for {p.valid_minutes} minutes.</p>
      <div className="mt-2">
        <ErrorMessage error={error} />
      </div>
    </Modal>
  );
}
