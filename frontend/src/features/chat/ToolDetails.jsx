import { useState } from "react";

// "Show details" under a reply, closed by default: each tool Genie called, with its inputs, a short
// result summary and the time taken. The server builds these (no confirmation ids or tokens) and
// leaves them out when GENIE_SHOW_STEPS is 0. Everything is shown as plain text.
function Inputs({ inputs }) {
  if (inputs && typeof inputs === "object") {
    const entries = Object.entries(inputs);
    if (!entries.length) return <span className="text-gray-400">none</span>;
    return entries.map(([k, v], i) => (
      <span key={k}>
        {i > 0 && ", "}
        <span className="text-gray-500">{k}</span>={typeof v === "string" ? v : JSON.stringify(v)}
      </span>
    ));
  }
  return inputs ? <span>{String(inputs)}</span> : <span className="text-gray-400">none</span>;
}

export default function ToolDetails({ details }) {
  const [open, setOpen] = useState(false);
  if (!details?.length) return null;
  return (
    <div className="mt-1 text-xs">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="text-gray-400 hover:text-orange-700 hover:underline"
      >
        {open ? "Hide details" : "Show details"}
      </button>
      {open && (
        <ol className="mt-1.5 space-y-1.5 rounded-lg border border-gray-100 bg-gray-50 p-2.5 text-gray-700">
          {details.map((d, i) => (
            <li key={`${d.id}-${i}`} className="break-words">
              <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                <span className="font-mono font-semibold text-gray-800">
                  {d.ok ? "✓" : "✗"} {d.tool}
                </span>
                {d.ms !== null && d.ms !== undefined && <span className="text-gray-400">{d.ms} ms</span>}
              </div>
              <div className="font-mono text-[11px]">
                <span className="text-gray-400">in: </span>
                <Inputs inputs={d.inputs} />
              </div>
              {d.summary && <div className="text-gray-600">{d.summary}</div>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
