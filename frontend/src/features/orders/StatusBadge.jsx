import { STATUS_INFO } from "./orderStatus.js";

// A small coloured pill with the order's status.
export default function StatusBadge({ status }) {
  const info = STATUS_INFO[status] ?? { label: status, tone: "bg-gray-100 text-gray-700" };
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${info.tone}`}>{info.label}</span>;
}
