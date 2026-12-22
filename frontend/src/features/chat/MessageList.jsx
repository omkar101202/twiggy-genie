import { useEffect, useRef } from "react";
import MessageBubble from "./MessageBubble.jsx";

const IDEAS = ["Something spicy under ₹300", "Show me paneer dishes", "What's in my cart?", "Track my last order"];

function Welcome({ onPick }) {
  return (
    <div className="flex h-full flex-col items-center justify-center text-center">
      <div className="text-5xl">🧞</div>
      <h2 className="mt-2 text-lg font-semibold text-gray-900">What would you like to eat?</h2>
      <p className="mt-1 text-sm text-gray-500">Genie uses your profile: city, diet and allergies.</p>
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        {IDEAS.map((idea) => (
          <button
            key={idea}
            onClick={() => onPick(idea)}
            className="rounded-full border border-orange-200 bg-orange-50 px-3 py-1 text-sm text-orange-700 hover:bg-orange-100"
          >
            {idea}
          </button>
        ))}
      </div>
    </div>
  );
}

// The scrolling list of messages; keeps the newest in view.
export default function MessageList({ messages, onPick, developerView = false }) {
  const end = useRef(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  if (!messages.length) return <Welcome onPick={onPick} />;
  return (
    <div className="space-y-4">
      {messages.map((m) => (
        <MessageBubble key={m.key} message={m} developerView={developerView} />
      ))}
      <div ref={end} />
    </div>
  );
}
