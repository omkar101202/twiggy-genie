import Button from "../../components/ui/Button.jsx";
import Modal from "../../components/ui/Modal.jsx";

// Asked when a dish comes from a different restaurant than the cart. The message comes from the backend.
export default function ReplaceCartDialog({ message, error, onReplace, onCancel }) {
  return (
    <Modal
      title="Start a new cart?"
      actions={
        <>
          <Button variant="secondary" onClick={onCancel}>
            {error ? "Close" : "Cancel"}
          </Button>
          {!error && <Button onClick={onReplace}>Replace cart</Button>}
        </>
      }
    >
      <p>{message}</p>
      {error ? (
        <p className="mt-2 text-red-700">{error} Your cart was not changed.</p>
      ) : (
        <p className="mt-2">Replacing removes the dishes in your current cart.</p>
      )}
    </Modal>
  );
}
