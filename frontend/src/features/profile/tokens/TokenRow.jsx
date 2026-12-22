import { useState } from "react";
import Button from "../../../components/ui/Button.jsx";
import Modal from "../../../components/ui/Modal.jsx";

// One live key: its name and dates, and Revoke (after a confirm).
export default function TokenRow({ token, onRevoke }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  async function revoke() {
    setBusy(true);
    await onRevoke(token.id);
    setBusy(false);
    setAsking(false);
  }

  return (
    <li className="flex items-center justify-between gap-3 py-3">
      <div>
        <p className="text-sm font-medium text-gray-900">{token.label}</p>
        <p className="text-xs text-gray-500">
          Created {new Date(token.created_at).toLocaleDateString()} · expires{" "}
          {new Date(token.expires_at).toLocaleDateString()}
        </p>
      </div>
      <Button variant="dangerOutline" className="px-3 py-1 text-sm" onClick={() => setAsking(true)}>
        Revoke
      </Button>
      {asking && (
        <Modal
          title={`Revoke "${token.label}"?`}
          actions={
            <>
              <Button variant="secondary" onClick={() => setAsking(false)} disabled={busy}>
                Keep it
              </Button>
              <Button variant="danger" onClick={revoke} disabled={busy}>
                {busy ? "Revoking…" : "Revoke"}
              </Button>
            </>
          }
        >
          Any app using this key loses access straight away.
        </Modal>
      )}
    </li>
  );
}
