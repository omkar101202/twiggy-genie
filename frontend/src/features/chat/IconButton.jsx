// A small round icon button with a tooltip (title) and a label for screen readers.
// pressed: shows it as switched on (for toggles).
export default function IconButton({ label, onClick, disabled = false, pressed, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      aria-pressed={pressed}
      className={`flex h-9 w-9 items-center justify-center rounded-full text-base disabled:opacity-40 ${
        pressed ? "bg-orange-100 text-orange-700" : "text-gray-500 hover:bg-gray-100"
      }`}
    >
      {children}
    </button>
  );
}
