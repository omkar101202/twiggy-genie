import { Link } from "react-router-dom";
import { getProfile } from "../../api/profile.js";
import { useApi } from "../../hooks/useApi.js";

// On the home page: asks new users to set up their profile, or shows a one-line summary.
export default function ProfilePrompt() {
  const { loading, data, error } = useApi(getProfile);
  if (loading) return null;

  if (error?.code === "PROFILE_NOT_SET") {
    return (
      <Link to="/profile" className="inline-block rounded-lg bg-orange-600 px-4 py-2 font-medium text-white">
        Set up your profile
      </Link>
    );
  }
  if (!data) return null;

  const p = data.profile;
  return (
    <p className="text-sm text-gray-600">
      Delivering to {p.city} · {p.diet} · {p.allergens.length ? `avoiding ${p.allergens.join(", ")}` : "no allergens"}{" "}
      ·{" "}
      <Link to="/profile" className="text-orange-600 hover:underline">
        Edit
      </Link>
    </p>
  );
}
