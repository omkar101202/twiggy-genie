import { useState } from "react";
import ToggleButton from "../../components/ui/ToggleButton.jsx";

const UNKNOWN_MESSAGE = "We don't know this one. We can only check dish names for it.";

// Buttons for the common allergens, plus a box to type any other one.
// `unrecognised` comes from the server after saving: those chips get a warning.
export default function AllergenPicker({ common, value, onChange, unrecognised, maxLength }) {
  const [typed, setTyped] = useState("");
  const commonValues = new Set(common.map((a) => a.value));
  const others = value.filter((a) => !commonValues.has(a));

  const has = (a) => value.includes(a);
  const toggle = (a) => onChange(has(a) ? value.filter((x) => x !== a) : [...value, a]);

  function addTyped() {
    const text = typed.trim().toLowerCase().replace(/\s+/g, " ");
    if (!text) return;
    // Typing a common one (by name or label) just switches its button on.
    const match = common.find((a) => a.value === text.replace(/ /g, "_") || a.label.toLowerCase() === text);
    const item = match ? match.value : text;
    if (!has(item)) onChange([...value, item]);
    setTyped("");
  }

  return (
    <fieldset>
      <legend className="block text-sm font-medium text-gray-700">Allergens</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {common.map((a) => (
          <ToggleButton key={a.value} on={has(a.value)} onClick={() => toggle(a.value)}>
            {a.label}
          </ToggleButton>
        ))}
      </div>

      {others.length > 0 && (
        <ul className="mt-3 space-y-1">
          {others.map((a) => (
            <li key={a} className="text-sm">
              <span className="inline-flex items-center gap-2 rounded-full bg-gray-100 px-3 py-1">
                {a}
                <button type="button" aria-label={`Remove ${a}`} onClick={() => toggle(a)} className="text-gray-500">
                  ×
                </button>
              </span>
              {unrecognised.includes(a) && <span className="ml-2 text-amber-700">{UNKNOWN_MESSAGE}</span>}
            </li>
          ))}
        </ul>
      )}

      <div className="mt-3 flex gap-2">
        <input
          value={typed}
          maxLength={maxLength}
          onChange={(e) => setTyped(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addTyped();
            }
          }}
          placeholder="Another allergen, e.g. mushroom"
          aria-label="Add another allergen"
          className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none focus:ring-1 focus:ring-orange-500"
        />
        <button type="button" onClick={addTyped} className="rounded-lg border border-gray-300 px-3 text-sm">
          Add
        </button>
      </div>
    </fieldset>
  );
}
