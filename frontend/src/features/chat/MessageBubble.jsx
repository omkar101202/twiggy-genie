import DishCards from "./DishCards.jsx";
import OrderCard from "./OrderCard.jsx";
import PreviewCard from "./PreviewCard.jsx";
import QuestionButtons from "./QuestionButtons.jsx";
import { displayText } from "./replyText.js";
import StepLine from "./StepLine.jsx";
import ToolDetails from "./ToolDetails.jsx";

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
// `previewCurrent`: this reply's bill is the one waiting for a yes. `orderLive`: its order card follows the order.
// `questionOpen`: this reply asked the question waiting for an answer, so it shows Yes / No.
export default function MessageBubble({
  message, previewCurrent, questionOpen, orderLive, busy, onConfirm, onAnswer, onEdit,
}) {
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
          {displayText(message.content) || (message.streaming ? <Typing /> : null)}
        </div>
        {questionOpen && <QuestionButtons busy={busy} onAnswer={(choice) => onAnswer(choice, message.id)} />}
        <DishCards dishes={message.dishes} />
        {message.preview && (
          <PreviewCard
            preview={message.preview}
            current={previewCurrent}
            busy={busy}
            onConfirm={() => onConfirm(message.id)}
            onEdit={onEdit}
          />
        )}
        {message.order && <OrderCard key={`${message.order.id}-${orderLive}`} order={message.order} live={orderLive} />}
        <StepLine steps={message.steps} />
        <ToolDetails details={message.details} />
      </div>
    </div>
  );
}
