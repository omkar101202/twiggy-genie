// Yes / No under the question Genie is waiting on (replace the cart, cancel, add a dish, add the rest of
// the last order). Answering never depends on wording or language. The server checks the question is
// still open; only the open one shows these buttons.
export const QUESTION_KINDS = ["cancel", "replace_cart", "add", "repeat"];

export default function QuestionButtons({ busy, onAnswer }) {
  return (
    <div className="mt-2 flex gap-2">
      <button
        onClick={() => onAnswer("yes")}
        disabled={busy}
        className="rounded-full bg-orange-600 px-4 py-1 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50"
      >
        Yes
      </button>
      <button
        onClick={() => onAnswer("no")}
        disabled={busy}
        className="rounded-full border border-gray-300 bg-white px-4 py-1 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
      >
        No
      </button>
    </div>
  );
}
