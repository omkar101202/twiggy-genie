import { Link } from "react-router-dom";
import Card from "../../components/ui/Card.jsx";
import { useAuth } from "../auth/useAuth.js";

const STEPS = [
  ["🧞", "Tell Genie what you feel like", "Type or tap 🎤 and say it, in English or Hinglish: \"something spicy under ₹300\"."],
  ["🛡️", "Only food that is safe for you", "Your diet and allergies are checked by the app on every dish, every time, not left to the AI."],
  ["🧾", "You see the bill first", "Genie never orders on its own. It shows the bill, and only your yes or Confirm places the order."],
  ["🛵", "Follow your order live", "The status updates by itself until it reaches you. You can cancel before it's being prepared."],
];

// A short public page from the footer's "How it works" link.
export default function HowItWorksPage() {
  const { user } = useAuth();
  return (
    <Card className="max-w-2xl">
      <h1 className="text-2xl font-bold text-gray-900">How Twiggy Genie works</h1>
      <ol className="mt-6 space-y-5">
        {STEPS.map(([icon, title, text]) => (
          <li key={title} className="flex gap-4">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-orange-50 text-xl" aria-hidden>
              {icon}
            </span>
            <div>
              <p className="font-semibold text-gray-800">{title}</p>
              <p className="text-sm text-gray-600">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-6 text-sm text-gray-600">
        Using an AI app like Claude Desktop? You can{" "}
        <Link to="/profile#connect" className="font-medium text-orange-600 hover:underline">connect it to Twiggy</Link>{" "}
        and order with the same safety checks.
      </p>
      <Link
        to={user ? "/genie" : "/signup"}
        className="mt-6 inline-block rounded-full bg-orange-600 px-5 py-2 text-sm font-semibold text-white hover:bg-orange-700"
      >
        {user ? "Talk to Genie" : "Create an account"}
      </Link>
    </Card>
  );
}
