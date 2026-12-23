import { useCallback, useEffect, useRef, useState } from "react";

// Always English (India): it also hears spoken Hinglish, written in Roman letters, which Genie
// understands. The browser can't detect the language by itself, so there is no switch.
const LANG = "en-IN";

const ERRORS = {
  "not-allowed": "Allow the microphone in your browser to talk to Genie.",
  "service-not-allowed": "Allow the microphone in your browser to talk to Genie.",
  "no-speech": "I didn't hear anything. Tap 🎤 and try again.",
  "audio-capture": "No microphone was found. You can type your message instead.",
};

// The mic: the browser's speech recognition turns speech into text, shown as it is heard.
// onText(text) gets everything heard so far in this go. It never sends anything by itself.
export function useSpeechInput(onText) {
  const Recognition = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
  const supported = Boolean(Recognition);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState(null);
  const recognizer = useRef(null);
  const onTextRef = useRef(onText);
  onTextRef.current = onText;

  const stop = useCallback(() => recognizer.current?.stop(), []);

  const start = useCallback(() => {
    if (!supported || recognizer.current) return;
    setError(null);
    const r = new Recognition();
    r.lang = LANG;
    r.interimResults = true;
    r.continuous = false;
    r.onresult = (e) => onTextRef.current(Array.from(e.results, (res) => res[0].transcript).join(""));
    r.onerror = (e) => {
      if (e.error !== "aborted") setError(ERRORS[e.error] ?? "Voice input stopped. Try again, or type your message.");
    };
    r.onend = () => {
      recognizer.current = null;
      setListening(false);
    };
    recognizer.current = r;
    try {
      r.start();
      setListening(true);
    } catch {
      recognizer.current = null;
      setError("Voice input couldn't start. Try again, or type your message.");
    }
  }, [Recognition, supported]);

  useEffect(() => () => recognizer.current?.abort(), []);

  return { supported, listening, error, start, stop };
}
