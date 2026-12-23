import { useEffect, useRef, useState } from "react";
import Button from "../../components/ui/Button.jsx";

export const MAX_CHARS = 1000; // the server refuses longer messages
const DEFAULT_PLACEHOLDER = "Ask Genie, e.g. “something spicy under ₹300”";

// Enter sends, Shift+Enter starts a new line. If the message didn't go through, the text stays.
// Each change of `focusSignal` puts the cursor in the box (e.g. after Edit on a bill).
export default function ChatInput({ onSend, disabled, placeholder = DEFAULT_PLACEHOLDER, focusSignal = 0 }) {
  const [text, setText] = useState("");
  const box = useRef(null);

  useEffect(() => {
    if (focusSignal) box.current?.focus();
  }, [focusSignal]);

  async function submit() {
    const message = text.trim();
    if (!message || disabled) return;
    setText("");
    const ok = await onSend(message);
    if (!ok) setText(message);
  }

  return (
    <form
      className="flex items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="flex-1">
        <textarea
          ref={box}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          maxLength={MAX_CHARS}
          rows={2}
          placeholder={placeholder}
          aria-label="Message to Genie"
          className="w-full resize-none rounded-xl border border-gray-300 px-3 py-2 focus:border-orange-500 focus:outline-none"
        />
        {text.length > MAX_CHARS * 0.8 && (
          <p className="text-right text-xs text-gray-400">
            {text.length}/{MAX_CHARS}
          </p>
        )}
      </div>
      <Button type="submit" disabled={disabled || !text.trim()} className="mb-2">
        {disabled ? "…" : "Send"}
      </Button>
    </form>
  );
}
