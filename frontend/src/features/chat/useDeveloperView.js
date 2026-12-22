import { useCallback, useState } from "react";

const KEY = "twiggy.genie.developerView";

function read() {
  try {
    return localStorage.getItem(KEY) === "on";
  } catch {
    return false;
  }
}

// Developer view shows Genie's full tool trace (tool name, inputs, result, time). Off by default;
// this browser remembers the choice. Customers only see the short friendly line of steps.
export function useDeveloperView() {
  const [on, setOn] = useState(read);
  const toggle = useCallback(() => {
    setOn((was) => {
      try {
        localStorage.setItem(KEY, was ? "off" : "on");
      } catch {
        // storage blocked: the switch still works until the page reloads
      }
      return !was;
    });
  }, []);
  return [on, toggle];
}
