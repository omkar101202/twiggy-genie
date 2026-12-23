// Cutlery and notes for the restaurant, on the bill and the order page. Notes are shown as plain text.
export default function CutleryAndNotes({ cutlery, notes, className = "" }) {
  if (cutlery === undefined) return null; // e.g. an answer without them
  return (
    <div className={`space-y-1 text-sm text-gray-600 ${className}`}>
      <p>Cutlery: {cutlery ? "Yes" : "No"}</p>
      {notes && (
        <p className="break-words">
          Notes for the restaurant: <span className="text-gray-800">“{notes}”</span>
        </p>
      )}
    </div>
  );
}
