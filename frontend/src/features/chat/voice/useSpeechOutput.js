import { useCallback, useEffect, useState } from "react";
import { remember, remembered } from "./storage.js";

const KEY = "twiggy.genie.readReplies";
const HINDI = /[\u0900-\u097F]/;

function pickVoice(lang) {
  const voices = window.speechSynthesis.getVoices();
  return voices.find((v) => v.lang === lang) || voices.find((v) => v.lang?.startsWith(lang.slice(0, 2)));
}

// Reads Genie's replies aloud with the browser's speech synthesis. It is given only the server's
// `spoken` text (no ids, no cards, no trace). Off by default; this browser remembers the switch.
// Reading stops on stop() (a new message, the mic), when switched off, and when the page is left.
export function useSpeechOutput() {
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;
  const [on, setOn] = useState(() => remembered(KEY, "off") === "on");

  const stop = useCallback(() => {
    if (supported) window.speechSynthesis.cancel();
  }, [supported]);

  const speak = useCallback(
    (text) => {
      if (!supported || !text) return;
      const synth = window.speechSynthesis;
      synth.cancel();
      const say = new SpeechSynthesisUtterance(text);
      say.lang = HINDI.test(text) ? "hi-IN" : "en-IN";
      const voice = pickVoice(say.lang);
      if (voice) say.voice = voice;
      synth.speak(say);
    },
    [supported],
  );

  const toggle = useCallback(() => {
    setOn((was) => {
      remember(KEY, was ? "off" : "on");
      if (was) stop();
      return !was;
    });
  }, [stop]);

  useEffect(() => stop, [stop]); // leaving the chat page stops reading

  return { supported, on, toggle, speak, stop };
}
