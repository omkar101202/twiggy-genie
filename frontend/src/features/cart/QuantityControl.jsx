// – n + buttons. Lowering is always allowed; raising can be turned off (canIncrease) for a dish
// that is no longer safe, or at the limit of 20.
export default function QuantityControl({ quantity, onChange, busy = false, canIncrease = true, max = 20 }) {
  const btn = "h-8 w-8 font-bold text-orange-700 transition hover:bg-orange-50 disabled:cursor-not-allowed disabled:opacity-40";
  return (
    <div className="inline-flex items-center rounded-lg border border-orange-300 bg-white">
      <button type="button" className={btn} disabled={busy} onClick={() => onChange(quantity - 1)} aria-label="One less">
        −
      </button>
      <span className="w-8 text-center text-sm font-semibold" aria-live="polite">
        {quantity}
      </span>
      <button
        type="button"
        className={btn}
        disabled={busy || !canIncrease || quantity >= max}
        onClick={() => onChange(quantity + 1)}
        aria-label="One more"
      >
        +
      </button>
    </div>
  );
}
