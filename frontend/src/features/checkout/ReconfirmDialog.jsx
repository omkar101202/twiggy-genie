import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Modal from "../../components/ui/Modal.jsx";

// Above Rs 2,000 the user must say yes a second time.
export default function ReconfirmDialog({ total, busy, error, onConfirm, onCancel }) {
  return (
    <Modal
      title="Please confirm again"
      actions={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={onConfirm} disabled={busy}>
            {busy ? "Placing…" : `Yes, order for ₹${total}`}
          </Button>
        </>
      }
    >
      <p>
        This order is <span className="font-semibold text-gray-900">₹{total}</span>, above ₹2,000. Do you still want to
        place it?
      </p>
      <div className="mt-2">
        <ErrorMessage error={error} />
      </div>
    </Modal>
  );
}
