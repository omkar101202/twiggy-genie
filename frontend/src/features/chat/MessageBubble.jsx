import DishCards from "./DishCards.jsx";
import { displayText } from "./replyText.js";
import ToolTrace from "./ToolTrace.jsx";

function Typing() {
  return (
    <span className="inline-flex gap-1" aria-label="Genie is typing">
      {[0, 150, 300].map((d) => (
        <span key={d} className="h-2 w-2 animate-bounce rounded-full bg-gray-400" style={{ animationDelay: `${d}ms` }} />
      ))}
    </span>
  );
}

// One message. Text is shown as plain text, never as HTML.
export default function MessageBubble({ message, developerView = false }) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-orange-600 px-4 py-2 text-white">
          {message.content}
        </p>
      </div>
    );
  }
  return (
    <div className="flex items-start gap-2">
      <span className="mt-1 text-2xl" aria-hidden>
        🧞
      </span>
      <div className="w-full max-w-[85%]">
        <div
          className={`inline-block whitespace-pre-wrap rounded-2xl rounded-tl-sm px-4 py-2 ${
            message.failed ? "bg-amber-50 text-amber-900" : "bg-white text-gray-800 shadow-sm"
          }`}
        >
          {displayText(message.content) || (message.pending ? <Typing /> : null)}
        </div>
        <DishCards dishes={message.dishes} />
        <ToolTrace tools={message.tools} developerView={developerView} />
      </div>
    </div>
  );
}
