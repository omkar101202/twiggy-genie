import { ApiError, NETWORK_ERROR, request } from "./client.js";

// Genie's chat. The reply streams as server-sent events: start, text, step (a short friendly step, when
// GENIE_SHOW_STEPS is on), cart_updated, then done or error. The browser never gets the tool trace.

export const getChat = () => request("/api/chat");

export const newConversation = () => request("/api/chat", { method: "POST", body: { new_conversation: true } });

function parseEvent(block) {
  let type = "message";
  const data = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) type = line.slice(7).trim();
    else if (line.startsWith("data: ")) data.push(line.slice(6));
  }
  if (!data.length) return null;
  try {
    return { type, data: JSON.parse(data.join("\n")) };
  } catch {
    return null;
  }
}

// Sends one message and calls onEvent(type, data) for each event as it arrives.
// confirmPreview: the reply id of the preview card whose Confirm was pressed.
// reorderDish: an "Order again" chip's dish id. Only the id is sent; the server writes the shown text.
// answer / answerTo: a Yes / No button ("yes" | "no") and the reply id of the question it answers.
// A refusal before streaming (too long, too fast, usage limit) throws an ApiError instead.
// voiceAuto: the mic sent this message by itself; the server never lets it answer a pending question.
export async function sendMessage(message, onEvent, { confirmPreview, reorderDish, answer, answerTo, voiceAuto } = {}) {
  const body = reorderDish != null ? { reorder_dish: reorderDish }
    : confirmPreview != null ? { message, confirm_preview: confirmPreview }
    : answer != null ? { answer, answer_to: answerTo }
    : voiceAuto ? { message, voice_auto: true } : { message };
  let res;
  try {
    res = await fetch("/api/chat", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw NETWORK_ERROR;
  }
  if (!res.headers.get("content-type")?.startsWith("text/event-stream")) {
    const err = (await res.json().catch(() => null))?.error;
    if (err) throw new ApiError(err.code, err.message, err.next_step, res.status);
    throw NETWORK_ERROR;
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    let chunk;
    try {
      chunk = await reader.read();
    } catch {
      throw NETWORK_ERROR;
    }
    if (chunk.done) break;
    buffer += chunk.value;
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const event = parseEvent(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
      if (event) onEvent(event.type, event.data);
    }
  }
}
