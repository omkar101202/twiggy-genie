import { useState } from "react";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import CartPanel from "./CartPanel.jsx";
import ChatInput from "./ChatInput.jsx";
import FloatingCartButton from "./FloatingCartButton.jsx";
import IconButton from "./IconButton.jsx";
import MessageList from "./MessageList.jsx";
import { reorderText } from "./OrderAgainChips.jsx";
import { useChat } from "./useChat.js";
import { usePhoneChatHeight } from "./usePhoneChatHeight.js";
import { QUESTION_KINDS } from "./QuestionButtons.jsx";
import SpeakerToggle from "./voice/SpeakerToggle.jsx";
import { useSpeechOutput } from "./voice/useSpeechOutput.js";

// Genie: the conversation, with the slim live cart beside it on wide screens (a floating cart button on a
// phone). A reply is read aloud (its server-made `spoken` text only) when the speaker is on, or always
// when the message was sent by voice.
export default function ChatPage() {
  const speaker = useSpeechOutput();
  const chat = useChat({
    onReply: (message, options = {}) => {
      if (message?.spoken && (speaker.on || options.byVoice)) speaker.speak(message.spoken);
    },
  });
  const [editing, setEditing] = useState(0); // counts Edit presses, to focus the input each time

  async function send(text, options) {
    speaker.stop();
    setEditing(0);
    return chat.send(text, options);
  }

  usePhoneChatHeight();
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_17rem] max-md:flex max-md:min-h-0 max-md:min-w-0 max-md:flex-1 max-md:flex-col max-md:gap-0">
      <section className="flex h-[calc(100dvh-9.5rem)] min-h-[26rem] flex-col rounded-2xl bg-gray-50 shadow-sm max-md:h-auto max-md:min-h-0 max-md:min-w-0 max-md:flex-1 max-md:rounded-none max-md:shadow-none">
        <header className="flex items-center justify-between gap-3 rounded-t-2xl border-b border-gray-200 bg-white px-4 py-2.5 max-md:rounded-none max-md:px-3 max-md:py-2">
          <div className="min-w-0">
            <h1 className="font-bold text-gray-900">Genie</h1>
            <p className="truncate text-xs text-gray-500">Finds food, fills your cart, and orders only after you say yes.</p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <SpeakerToggle speaker={speaker} />
            <IconButton label="New conversation" onClick={chat.startOver} disabled={chat.sending}>
              ✚
            </IconButton>
          </div>
        </header>
        <div className="flex-1 overflow-y-auto px-4 py-4 max-md:min-h-0 max-md:overflow-x-hidden max-md:px-3 max-md:pb-2">
          {chat.loading ? <Loading text="Loading your conversation…" /> : (
            <MessageList
              messages={chat.messages}
              pending={chat.pending}
              busy={chat.sending}
              onPick={send}
              onReorder={(dish) => send(reorderText(dish), { reorderDish: dish.id })}
              onConfirm={(id) => send("Confirm", { confirmPreview: id })}
              onAnswer={(choice, id) => send(choice === "yes" ? "Yes" : "No", { answer: choice, answerTo: id })}
              onEdit={() => setEditing((n) => n + 1)}
            />
          )}
        </div>
        <div className="max-md:relative">
        <FloatingCartButton />
        <div className="space-y-2 rounded-b-2xl border-t border-gray-200 bg-white px-3 py-2.5 max-md:rounded-none max-md:px-2 max-md:pb-[max(0.5rem,env(safe-area-inset-bottom))] max-md:pt-2">
          <ErrorMessage
            error={chat.error && { message: [chat.error.message, chat.error.nextStep].filter(Boolean).join(" ") }}
          />
          <ChatInput
            onSend={send}
            onListen={speaker.stop}
            holdVoice={chat.pending?.kind === "order" || QUESTION_KINDS.includes(chat.pending?.kind)}
            disabled={chat.sending || chat.loading}
            focusSignal={editing}
            placeholder={editing ? "Tell Genie what to change…" : undefined}
          />
        </div>
        </div>
      </section>
      <CartPanel />
    </div>
  );
}
