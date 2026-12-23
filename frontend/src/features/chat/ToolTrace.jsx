import { useState } from "react";

// What Genie did for one reply: a short friendly line of steps. In developer view, "Details" opens the full
// trace (tool name, inputs, result and time); customers never see it.

// Refusals that are part of the plan, not failures: Genie asked the user first.
const ASKED = {
  RESTAURANT_CONFLICT: { icon: "🛒", text: "Cart has another restaurant: asked you first" },
  ASK_USER_FIRST: { icon: "✋", text: "Asked before cancelling" },
  ASK_BEFORE_SWAPPING: { icon: "✋", text: "Not what you asked for: asked you first" },
  RECONFIRMATION_REQUIRED: { icon: "✋", text: "Above ₹2,000: asking once more" },
};
const NOT_PLACED = { CONFIRMATION_STALE: "Cart changed: not placed", CONFIRMATION_EXPIRED: "Bill expired: not placed",
  CONFIRMATION_USED: "Bill already used: not placed", CONFIRMATION_NOT_FOUND: "Bill out of date: not placed" };

function stepLabel(tool) {
  const a = typeof tool.arguments === "object" && tool.arguments ? tool.arguments : {};
  if (tool.running) return { icon: "⏳", text: "Working…" };
  if (ASKED[tool.code]) return ASKED[tool.code];
  if (NOT_PLACED[tool.code]) return { icon: "⛔", text: NOT_PLACED[tool.code] };
  if (!tool.ok) return { icon: "⛔", text: tool.name === "add_to_cart" ? "Couldn't add to cart" : "Refused" };
  // Steps the app ran after the user's yes carry their own label ("Placed after your confirmation").
  if (tool.by === "code" && tool.name !== "preview_order") return { icon: "✅", text: tool.summary };
  switch (tool.name) {
    case "preview_order":
      return { icon: "🧾", text: tool.by === "code" ? "Prepared a new bill" : "Prepared your bill" };
    case "cancel_order":
      return { icon: "✅", text: "Cancelled" };
    case "search_restaurants": {
      const bits = [a.query && `“${a.query}”`, a.cuisine, a.min_spice >= 4 && "spicy", a.max_price && `under ₹${a.max_price}`];
      return { icon: "🔎", text: `Searched ${bits.filter(Boolean).join(" ") || "restaurants"}` };
    }
    case "get_menu":
      return { icon: "📖", text: "Opened a menu" };
    case "add_to_cart":
      return { icon: "🛒", text: a.quantity === 0 ? "Removed from cart" : "Updated your cart" };
    case "view_cart":
      return { icon: "🧾", text: "Checked your cart" };
    case "track_order":
      return { icon: "🛵", text: "Checked your order" };
    default:
      return { icon: "⚙️", text: tool.name };
  }
}

function Details({ tools }) {
  return (
    <ul className="mt-2 divide-y divide-gray-200 rounded-lg border border-gray-200 bg-gray-50 px-3 text-left">
      {tools.map((t) => (
        <li key={t.id} className="space-y-1 py-2">
          <div className="flex items-center gap-2 text-xs">
            <code className="font-semibold text-gray-700">{t.name}</code>
            {t.code && <span className="rounded bg-red-100 px-1.5 text-red-700">{t.code}</span>}
            {!t.running && <span className="ml-auto text-gray-400">{t.ms} ms</span>}
          </div>
          <code className="block break-all text-xs text-gray-500">inputs: {JSON.stringify(t.arguments)}</code>
          {t.summary && <p className="text-xs text-gray-600">result: {t.summary}</p>}
        </li>
      ))}
    </ul>
  );
}

export default function ToolTrace({ tools, developerView = false }) {
  const [open, setOpen] = useState(false);
  if (!tools?.length) return null;
  const showDetails = developerView && open;
  return (
    <div className="mt-1.5">
      <div className="flex flex-wrap items-center gap-1.5 text-xs text-gray-500">
        {tools.map((t) => {
          const { icon, text } = stepLabel(t);
          return (
            <span key={t.id} className="rounded-full bg-white px-2 py-0.5 shadow-sm">
              <span aria-hidden>{icon}</span> {text}
            </span>
          );
        })}
        {developerView && (
          <button type="button" onClick={() => setOpen((o) => !o)} className="px-1 text-gray-400 hover:text-orange-600">
            {open ? "Hide details ▴" : "Details ▾"}
          </button>
        )}
      </div>
      {showDetails && <Details tools={tools} />}
    </div>
  );
}
