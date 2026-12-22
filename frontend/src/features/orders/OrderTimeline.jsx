import { STATUS_INFO, timeOf } from "./orderStatus.js";

// The stages of an order, each with its time: reached ones are filled in, the current one is bold.
export default function OrderTimeline({ timeline, status }) {
  return (
    <ol className="space-y-3">
      {timeline.map((step) => {
        const info = STATUS_INFO[step.status];
        const current = step.status === status;
        return (
          <li key={step.status} className="flex items-center gap-3">
            <span
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-base ${
                step.reached ? "bg-orange-100" : "bg-gray-100 opacity-50"
              }`}
            >
              {info.icon}
            </span>
            <span className={`flex-1 text-sm ${current ? "font-semibold text-gray-900" : step.reached ? "text-gray-700" : "text-gray-400"}`}>
              {info.label}
            </span>
            <span className={`text-xs ${step.reached ? "text-gray-500" : "text-gray-400"}`}>
              {step.reached ? "" : "about "}
              {timeOf(step.at)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
