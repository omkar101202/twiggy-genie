import { useEffect, useRef, useState } from "react";
import MicButton from "./voice/MicButton.jsx";
import MicHint, { useMicHint } from "./voice/MicHint.jsx";
import { useSpeechInput } from "./voice/useSpeechInput.js";
import { useIsPhone } from "./usePhoneChatHeight.js";

export const MAX_CHARS = 1000; // the server refuses longer messages
const DEFAULT_PLACEHOLDER = "Ask Genie, e.g. “something spicy under ₹300”";
const PHONE_PLACEHOLDER = "Ask Genie…"; // the long one wraps and is cut off on a phone
const AUTO_SEND_SECONDS = 2;

// One rounded box: 🎤 inside on the left, the round send button inside on the right.
// Enter sends, Shift+Enter starts a new line. If the message didn't go through, the text stays.
// Each change of `focusSignal` puts the cursor in the box (e.g. after Edit on a bill).
// The mic fills the box. When you stop talking it sends by itself after AUTO_SEND_SECONDS, unless you
// touch the box first, or `holdVoice` is set: a bill or a Yes / No question is open, so what was heard
// waits for Send (the server also refuses to let a mic-sent message answer one).
// onSend(message, { byVoice, voiceAuto }): byVoice when the mic wrote it, so its reply is read aloud.
// onListen: the mic started (any reply being read aloud stops).
export default function ChatInput({
  onSend, onListen, disabled, holdVoice = false, placeholder, focusSignal = 0,
}) {
  const phone = useIsPhone();
  const hintText = placeholder ?? (phone ? PHONE_PLACEHOLDER : DEFAULT_PLACEHOLDER);
  const [text, setText] = useState("");
  const [countdown, setCountdown] = useState(null); // seconds left before the mic's text is sent
  const box = useRef(null);
  const before = useRef(""); // the text typed before this go of the mic
  const byVoice = useRef(false);
  const heardThisGo = useRef(false);
  const mic = useSpeechInput((heard) => {
    byVoice.current = true;
    heardThisGo.current = true;
    setText(((before.current ? `${before.current} ` : "") + heard.trimStart()).slice(0, MAX_CHARS));
  });
  const hint = useMicHint();
  const wasListening = useRef(false);
  const rows = Math.min(5, Math.max(1, text.split("\n").length)); // grows with Shift+Enter lines

  useEffect(() => {
    if (focusSignal) box.current?.focus();
  }, [focusSignal]);

  // The mic stopped after hearing something: start the countdown (never while a question is open).
  useEffect(() => {
    if (wasListening.current && !mic.listening && heardThisGo.current && !holdVoice && !mic.error) {
      setCountdown(AUTO_SEND_SECONDS);
    }
    wasListening.current = mic.listening;
  }, [mic.listening, mic.error, holdVoice]);

  useEffect(() => {
    if (countdown === null) return undefined;
    if (holdVoice || disabled) {
      setCountdown(null);
      return undefined;
    }
    if (countdown === 0) {
      setCountdown(null);
      submit({ voiceAuto: true });
      return undefined;
    }
    const tick = setTimeout(() => setCountdown((s) => (s === null ? null : s - 1)), 1000);
    return () => clearTimeout(tick);
  }, [countdown, holdVoice, disabled]); // eslint-disable-line react-hooks/exhaustive-deps

  const cancelCountdown = () => setCountdown(null);

  function listen() {
    hint.done();
    cancelCountdown();
    before.current = text.trim();
    heardThisGo.current = false;
    onListen?.();
    mic.start();
  }

  async function submit({ voiceAuto = false } = {}) {
    const message = text.trim();
    if (!message || disabled) return;
    cancelCountdown();
    mic.stop();
    const voice = byVoice.current;
    byVoice.current = false;
    heardThisGo.current = false;
    setText("");
    const ok = await onSend(message, { byVoice: voice, voiceAuto: voiceAuto && voice });
    if (!ok) {
      setText(message);
      byVoice.current = voice;
    }
  }

  return (
    <div className="space-y-1">
      {mic.supported && <MicHint hint={hint} />}
      {mic.error && <p className="text-xs text-amber-700">{mic.error}</p>}
      {countdown !== null && (
        <p className="text-xs text-gray-500" role="status">
          Sending in {countdown} s… (tap the box to edit)
        </p>
      )}
      {holdVoice && byVoice.current && text.trim() && !mic.listening && (
        <p className="text-xs text-gray-500">Genie is waiting for your answer: check it, then press Send.</p>
      )}
      <form
        className="flex items-end gap-1 rounded-3xl border border-gray-300 bg-white py-1 pl-1.5 pr-1.5 focus-within:border-orange-500 focus-within:ring-1 focus-within:ring-orange-500"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {mic.supported && <MicButton mic={mic} disabled={disabled} onStart={listen} />}
        <div className="min-w-0 flex-1">
          <textarea
            ref={box}
            value={text}
            onChange={(e) => {
              cancelCountdown();
              setText(e.target.value);
              if (!e.target.value.trim()) byVoice.current = false; // cleared: the next message is typed
            }}
            onFocus={cancelCountdown}
            onClick={cancelCountdown}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            maxLength={MAX_CHARS}
            rows={rows}
            placeholder={mic.listening ? "Listening…" : hintText}
            aria-label="Message to Genie"
            className="block max-h-40 w-full resize-none bg-transparent px-2 py-2 text-sm focus:outline-none max-md:max-h-28 max-md:text-base"
          />
        </div>
        <button
          type="submit"
          disabled={disabled || !text.trim()}
          aria-label="Send"
          title="Send (Enter). Shift+Enter adds a new line."
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-orange-600 text-white hover:bg-orange-700 disabled:bg-gray-200 disabled:text-gray-400"
        >
          {disabled ? "…" : "➤"}
        </button>
      </form>
      {text.length > MAX_CHARS * 0.8 && (
        <p className="pr-3 text-right text-xs text-gray-400">
          {text.length}/{MAX_CHARS}
        </p>
      )}
    </div>
  );
}
