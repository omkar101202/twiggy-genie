import { useEffect, useState } from "react";

const PHONE = "(max-width: 767px)";

// True under 768px (the same width as Tailwind's max-md:), and follows the screen as it changes.
export function useIsPhone() {
  const [phone, setPhone] = useState(() => window.matchMedia(PHONE).matches);
  useEffect(() => {
    const query = window.matchMedia(PHONE);
    const update = () => setPhone(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return phone;
}

// On a phone only: sets --chat-height to the height of the screen that is actually visible, so the Genie
// page (header, messages, input) fits it and the input stays above the on-screen keyboard. The layout
// uses it in max-md: classes, with 100dvh as the fallback; wider screens never read it.
export function usePhoneChatHeight() {
  useEffect(() => {
    const root = document.documentElement;
    const viewport = window.visualViewport;
    const phone = window.matchMedia(PHONE);
    const update = () => {
      if (!phone.matches || !viewport) {
        root.style.removeProperty("--chat-height");
        return;
      }
      root.style.setProperty("--chat-height", `${Math.round(viewport.height)}px`);
      if (window.scrollY) window.scrollTo(0, 0); // iOS may scroll the page up when the keyboard opens
    };
    update();
    viewport?.addEventListener("resize", update);
    phone.addEventListener("change", update);
    return () => {
      viewport?.removeEventListener("resize", update);
      phone.removeEventListener("change", update);
      root.style.removeProperty("--chat-height");
    };
  }, []);
}
