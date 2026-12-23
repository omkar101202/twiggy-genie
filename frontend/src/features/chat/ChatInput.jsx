import { useEffect, useRef, useState } from "react";
import Button from "../../components/ui/Button.jsx";
import MicButton from "./voice/MicButton.jsx";
import MicHint, { useMicHint } from "./voice/MicHint.jsx";
import { useSpeechInput } from "./voice/useSpeechInput.js";

export const MAX_CHARS = 1000; // the server refuses longer messages
const DEFAULT_PLACEHOLDER = "Ask Genie, e.g. “something spicy under ₹300”";
const AUTO_SEND_SECONDS = 2;

// Enter sends, Shift+Enter starts a new line. If the message didn't go through, the text stays.
// Each change of `focusSignal` puts the cursor in the box (e.g. after Edit on a bill).
// The mic fills the box. When you stop talking it sends by itself after AUTO_SEND_SECONDS, unless you
// touch the box first, or `holdVoice` is set: a bill or a Yes / No question is open, so what was heard
// waits for Send (the server also refuses to let a mic-sent message answer one).
// onSend(message, { byVoice, voiceAuto }): byVoice when the mic wrote it, so its reply is read aloud.
// onListen: the mic started (any reply being read aloud stops).
export default function ChatInput({
  onSend, onListen, disabled, holdVoice = false, placeholder = DEFAULT_PLACEHOLDER, focusSignal = 0,
}) {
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
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {mic.supported && <MicButton mic={mic} disabled={disabled} onStart={listen} />}
        <div className="flex-1">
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
            rows={2}
            placeholder={mic.listening ? "Listening…" : placeholder}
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
    </div>
  );
}
