import { useState } from "react";
import { remember, remembered } from "./storage.js";

const KEY = "twiggy.genie.micHintSeen";

// "Tap 🎤 to talk to Genie." shown once per browser, until the mic is used or the hint is closed.
export function useMicHint() {
  const [show, setShow] = useState(() => remembered(KEY, "no") !== "yes");
  const done = () => {
    remember(KEY, "yes");
    setShow(false);
  };
  return { show, done };
}

export default function MicHint({ hint }) {
  if (!hint.show) return null;
  return (
    <p className="flex items-center justify-between rounded-lg bg-orange-50 px-3 py-1 text-xs text-orange-800">
      <span>Tap 🎤 to talk to Genie.</span>
      <button type="button" onClick={hint.done} aria-label="Close the hint" className="px-1 text-orange-600">
        ✕
      </button>
    </p>
  );
}
