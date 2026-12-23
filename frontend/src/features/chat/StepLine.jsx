// What Genie did for one reply, on one short line: "🔎 Searched restaurants · 🛒 Added Idli Sambar · 🧾 Bill
// ready". The server writes these steps (no ids or technical words) and leaves them out when
// GENIE_SHOW_STEPS is 0.
export default function StepLine({ steps }) {
  if (!steps?.length) return null;
  return (
    <p className="mt-1.5 text-xs text-gray-500">
      {steps.map((s, i) => (
        <span key={`${s.id}-${i}`}>
          {i > 0 && <span className="px-1 text-gray-300">·</span>}
          <span aria-hidden>{s.icon}</span> {s.text}
        </span>
      ))}
    </p>
  );
}
