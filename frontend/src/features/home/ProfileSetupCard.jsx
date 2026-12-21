import { Link } from "react-router-dom";

// Shown to new users: we need their diet, allergens and address before showing food.
export default function ProfileSetupCard() {
  return (
    <div className="mx-auto max-w-lg rounded-2xl bg-white p-8 text-center shadow-sm">
      <div className="text-5xl">🍽️</div>
      <h1 className="mt-3 text-2xl font-bold text-gray-900">Tell us about you</h1>
      <p className="mt-2 text-gray-600">
        Set your diet, allergens and delivery address, and we'll show restaurants and dishes that are safe for you.
      </p>
      <Link to="/profile" className="mt-6 inline-block rounded-lg bg-orange-600 px-5 py-2 font-medium text-white hover:bg-orange-700">
        Set up your profile
      </Link>
    </div>
  );
}
