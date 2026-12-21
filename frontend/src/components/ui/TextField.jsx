import { useId } from "react";

// A labelled text input. onChange receives the new value, not the event.
export default function TextField({ label, value, onChange, ...inputProps }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-gray-700">
        {label}
      </label>
      <input
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-orange-500 focus:outline-none focus:ring-1 focus:ring-orange-500"
        {...inputProps}
      />
    </div>
  );
}
