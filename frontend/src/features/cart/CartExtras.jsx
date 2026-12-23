// "Send cutlery" and "Notes for the restaurant" on the cart page. The parent keeps the notes draft so it
// can save it before Review order; the checkbox saves at once. The server cleans and checks both.
export const MAX_NOTES = 200;

export default function CartExtras({ cutlery, notes, onCutlery, onNotes, onNotesDone, disabled, error }) {
  return (
    <div className="space-y-3">
      <label className="flex cursor-pointer items-center gap-2 text-sm text-gray-700">
        <input
          type="checkbox"
          className="h-4 w-4 rounded border-gray-300 accent-orange-600"
          checked={cutlery}
          disabled={disabled}
          onChange={(e) => onCutlery(e.target.checked)}
        />
        Send cutlery
      </label>
      <div>
        <label htmlFor="cart-notes" className="text-sm font-medium text-gray-700">
          Notes for the restaurant <span className="font-normal text-gray-400">(optional)</span>
        </label>
        <textarea
          id="cart-notes"
          rows={3}
          maxLength={MAX_NOTES}
          value={notes}
          disabled={disabled}
          onChange={(e) => onNotes(e.target.value)}
          onBlur={onNotesDone}
          placeholder="e.g. Less spicy, please ring the bell"
          className="mt-1 w-full resize-none rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none focus:ring-1 focus:ring-orange-500"
        />
        <div className="flex justify-between text-xs text-gray-400">
          <span>{error ? <span className="text-red-600">{error}</span> : "Only the restaurant reads this."}</span>
          <span>
            {notes.length}/{MAX_NOTES}
          </span>
        </div>
      </div>
    </div>
  );
}
