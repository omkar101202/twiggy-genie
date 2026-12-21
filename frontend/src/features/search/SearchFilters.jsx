import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import TextField from "../../components/ui/TextField.jsx";

const SPICE = ["", "0", "1", "2", "3", "4", "5"];

function SpiceSelect({ label, value, onChange }) {
  return (
    <label className="block text-sm font-medium text-gray-700">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2"
      >
        {SPICE.map((s) => (
          <option key={s} value={s}>
            {s === "" ? "Any" : s}
          </option>
        ))}
      </select>
    </label>
  );
}

// The filters panel. The search text itself is typed in the header.
// Remount it (key) when the address changes so it shows the current filters.
export default function SearchFilters({ initial, onApply, onClear, busy }) {
  const [f, setF] = useState(initial);
  const set = (key) => (value) => setF((prev) => ({ ...prev, [key]: value }));

  return (
    <details className="rounded-xl border border-gray-200 bg-white p-4" open={Object.values(initial).some(Boolean)}>
      <summary className="cursor-pointer text-sm font-medium text-gray-700">Filters</summary>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onApply(f);
        }}
        className="mt-3 space-y-4"
      >
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <TextField label="Cuisine" value={f.cuisine} onChange={set("cuisine")} placeholder="e.g. South Indian" />
          <TextField label="Max price (₹)" type="number" min="1" value={f.max_price} onChange={set("max_price")} />
          <TextField label="Min rating" type="number" min="0" max="5" step="0.1" value={f.min_rating} onChange={set("min_rating")} />
          <TextField label="Max delivery (min)" type="number" min="1" value={f.max_eta_minutes} onChange={set("max_eta_minutes")} />
          <SpiceSelect label="Min spice" value={f.min_spice} onChange={set("min_spice")} />
          <SpiceSelect label="Max spice" value={f.max_spice} onChange={set("max_spice")} />
          <TextField
            label="Also avoid (comma separated)"
            value={f.extra_allergens}
            onChange={set("extra_allergens")}
            placeholder="e.g. mushroom, soy"
          />
          <label className="flex items-center gap-2 self-end pb-2 text-sm text-gray-700">
            <input type="checkbox" checked={f.veg_only} onChange={(e) => set("veg_only")(e.target.checked)} />
            Veg only
          </label>
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            {busy ? "Searching…" : "Apply filters"}
          </Button>
          <Button type="button" variant="secondary" onClick={onClear}>
            Clear
          </Button>
        </div>
      </form>
    </details>
  );
}
