import { useCallback, useEffect, useRef, useState } from "react";
import * as chatApi from "../../api/chat.js";
import { useCart } from "../cart/useCart.js";

let nextKey = 0;
const key = () => `local-${++nextKey}`;

// The conversation on screen. Messages come from the server (history, or a streamed reply that is
// replaced by the saved one when it finishes). The cart is never built from the reply's text: after any
// cart tool runs, the cart reloads from GET /api/cart.
export function useChat() {
  const { refresh: refreshCart } = useCart();
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const sendingRef = useRef(false);

  useEffect(() => {
    let active = true;
    chatApi
      .getChat()
      .then((c) => active && setMessages(c.messages.map((m) => ({ ...m, key: `m-${m.id}` }))))
      .catch((err) => active && setError(err))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  // Returns true when the message went through; false gives the text back to the input box.
  const send = useCallback(
    async (text) => {
      if (sendingRef.current) return false;
      sendingRef.current = true;
      setSending(true);
      setError(null);
      const mine = { key: key(), role: "user", content: text };
      const reply = { key: key(), role: "assistant", content: "", tools: [], pending: true };
      setMessages((ms) => [...ms, mine, reply]);
      const update = (change) => setMessages((ms) => ms.map((m) => (m.key === reply.key ? change(m) : m)));
      const removeBoth = () => setMessages((ms) => ms.filter((m) => m.key !== mine.key && m.key !== reply.key));
      let ok = true;

      try {
        await chatApi.sendMessage(text, (type, data) => {
          if (type === "text") update((m) => ({ ...m, content: m.content + data.delta }));
          else if (type === "tool_call") update((m) => ({ ...m, tools: [...m.tools, { ...data, running: true }] }));
          else if (type === "tool_result")
            update((m) => ({ ...m, tools: m.tools.map((t) => (t.id === data.id ? data : t)) }));
          else if (type === "cart_updated") refreshCart();
          else if (type === "done") update(() => ({ ...data.message, key: reply.key }));
          else if (type === "error") {
            ok = false;
            if (data.saved) {
              update(() => ({ ...data.saved, key: reply.key, failed: true }));
            } else {
              removeBoth(); // nothing was saved, so nothing half-finished stays on screen
              setError({ message: data.error.message, nextStep: data.error.next_step });
            }
          }
        });
      } catch (err) {
        ok = false;
        removeBoth();
        setError(err);
      } finally {
        sendingRef.current = false;
        setSending(false);
        refreshCart();
      }
      return ok;
    },
    [refreshCart],
  );

  const startOver = useCallback(async () => {
    setError(null);
    try {
      await chatApi.newConversation();
      setMessages([]);
    } catch (err) {
      setError(err);
    }
  }, []);

  return { messages, loading, sending, error, send, startOver };
}
