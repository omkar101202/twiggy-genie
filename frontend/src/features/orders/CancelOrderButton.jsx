import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import Modal from "../../components/ui/Modal.jsx";

// "Cancel order", with a pop-up asking the user to confirm first.
export default function CancelOrderButton({ onCancel, cancelling }) {
  const [asking, setAsking] = useState(false);

  async function confirm() {
    await onCancel();
    setAsking(false);
  }

  return (
    <>
      <Button variant="dangerOutline" className="w-full" onClick={() => setAsking(true)}>
        Cancel order
      </Button>
      {asking && (
        <Modal
          title="Cancel this order?"
          actions={
            <>
              <Button variant="secondary" onClick={() => setAsking(false)} disabled={cancelling}>
                Keep order
              </Button>
              <Button variant="danger" onClick={confirm} disabled={cancelling}>
                {cancelling ? "Cancelling…" : "Yes, cancel"}
              </Button>
            </>
          }
        >
          Orders can be cancelled only until the restaurant starts preparing them.
        </Modal>
      )}
    </>
  );
}
