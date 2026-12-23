import { useCallback, useEffect, useRef, useState } from "react";
import * as chatApi from "../../api/chat.js";
import { useCart } from "../cart/useCart.js";
import { ordersChanged } from "../orders/useActiveOrders.js";

let nextKey = 0;
const key = () => `local-${++nextKey}`;

// The conversation on screen. Messages come from the server (history, or a streamed reply that is
// replaced by the saved one when it finishes). The cart is never built from the reply's text: after any
// cart tool runs, the cart reloads from GET /api/cart.
// `pending` is the server's word on what the next message may say yes to: {kind, message_id} or null.
// The server forgets it as soon as a message arrives, so it is cleared here on sending too.
// onReply(message, options): a new reply finished (saved), with the options it was sent with, so the
// page can read its `spoken` text aloud. Not called for history loaded from the server.
export function useChat({ onReply } = {}) {
  const { refresh: refreshCart } = useCart();
  const onReplyRef = useRef(onReply);
  onReplyRef.current = onReply;
  const [messages, setMessages] = useState([]);
  const [pending, setPending] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const sendingRef = useRef(false);

  useEffect(() => {
    let active = true;
    chatApi
      .getChat()
      .then((c) => {
        if (!active) return;
        setMessages(c.messages.map((m) => ({ ...m, key: `m-${m.id}` })));
        setPending(c.pending ?? null);
      })
      .catch((err) => active && setError(err))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  // Returns true when the message went through; false gives the text back to the input box.
  // options.confirmPreview: Confirm on that preview card (the server checks it is still the current one).
  // options.reorderDish: an "Order again" chip; `text` is only the local bubble until the saved one arrives.
  const send = useCallback(
    async (text, options = {}) => {
      if (sendingRef.current) return false;
      sendingRef.current = true;
      setSending(true);
      setError(null);
      const before = pending;
      setPending(null);
      const mine = { key: key(), role: "user", content: text };
      const reply = { key: key(), role: "assistant", content: "", steps: [], streaming: true };
      setMessages((ms) => [...ms, mine, reply]);
      const update = (change) => setMessages((ms) => ms.map((m) => (m.key === reply.key ? change(m) : m)));
      const removeBoth = () => setMessages((ms) => ms.filter((m) => m.key !== mine.key && m.key !== reply.key));
      let ok = true;
      let started = false;

      try {
        await chatApi.sendMessage(
          text,
          (type, data) => {
            if (type === "start") started = true;
            else if (type === "text") update((m) => ({ ...m, content: m.content + data.delta }));
            else if (type === "step") {
              const { detail, ...shown } = data; // each live step carries its "Show details" entry
              update((m) => ({
                ...m,
                steps: [...(m.steps ?? []), shown],
                details: detail ? [...(m.details ?? []), detail] : m.details,
              }));
            }
            else if (type === "cart_updated") refreshCart();
            else if (type === "done") {
              update(() => ({ ...data.message, key: reply.key }));
              if (data.message?.order) ordersChanged(); // placed or cancelled: the active order bar looks again
              setPending(data.pending ?? null);
              onReplyRef.current?.(data.message, options);
            } else if (type === "error") {
              ok = false;
              setPending(data.pending ?? null);
              if (data.saved) {
                update(() => ({ ...data.saved, key: reply.key, failed: true }));
                onReplyRef.current?.(data.saved, options);
              } else {
                removeBoth(); // nothing was saved, so nothing half-finished stays on screen
                setError({ message: data.error.message, nextStep: data.error.next_step });
              }
            }
          },
          options,
        );
      } catch (err) {
        ok = false;
        removeBoth();
        if (!started) setPending(before); // refused before it reached the conversation: nothing changed
        setError(err);
      } finally {
        sendingRef.current = false;
        setSending(false);
        refreshCart();
      }
      return ok;
    },
    [refreshCart, pending],
  );

  const startOver = useCallback(async () => {
    setError(null);
    try {
      await chatApi.newConversation();
      setMessages([]);
      setPending(null);
    } catch (err) {
      setError(err);
    }
  }, []);

  return { messages, pending, loading, sending, error, send, startOver };
}
