import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import CartPanel from "./CartPanel.jsx";
import ChatInput from "./ChatInput.jsx";
import MessageList from "./MessageList.jsx";
import { reorderText } from "./OrderAgainChips.jsx";
import { useChat } from "./useChat.js";
import { useDeveloperView } from "./useDeveloperView.js";
import { QUESTION_KINDS } from "./QuestionButtons.jsx";
import SpeakerToggle from "./voice/SpeakerToggle.jsx";
import { useSpeechOutput } from "./voice/useSpeechOutput.js";

// Genie: the conversation on the left, the live cart on the right.
// A reply is read aloud (its server-made `spoken` text only) when the speaker switch is on, or always
// when the message was sent by voice.
export default function ChatPage() {
  const speaker = useSpeechOutput();
  const chat = useChat({
    onReply: (message, options = {}) => {
      if (message?.spoken && (speaker.on || options.byVoice)) speaker.speak(message.spoken);
    },
  });
  const [developerView, toggleDeveloperView] = useDeveloperView();
  const [editing, setEditing] = useState(0); // counts Edit presses, to focus the input each time

  async function send(text, options) {
    speaker.stop();
    setEditing(0);
    return chat.send(text, options);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="flex h-[calc(100vh-11rem)] min-h-[28rem] flex-col rounded-2xl bg-gray-50 shadow-sm lg:col-span-2">
        <header className="flex items-center justify-between border-b border-gray-200 bg-white px-5 py-3 rounded-t-2xl">
          <div>
            <h1 className="font-bold text-gray-900">Genie</h1>
            <p className="text-xs text-gray-500">Finds food, fills your cart, and orders only after you say yes.</p>
          </div>
          <div className="flex items-center gap-4">
            <SpeakerToggle speaker={speaker} />
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-gray-400" title="Show tool details">
              <input type="checkbox" checked={developerView} onChange={toggleDeveloperView} className="accent-orange-600" />
              Developer view
            </label>
            <Button variant="secondary" onClick={chat.startOver} disabled={chat.sending}>
              New conversation
            </Button>
          </div>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">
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
              developerView={developerView}
            />
          )}
        </div>
        <div className="space-y-2 border-t border-gray-200 bg-white px-5 py-3 rounded-b-2xl">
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
      </section>
      <CartPanel />
    </div>
  );
}
