import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../features/auth/useAuth.js";
import Button from "../ui/Button.jsx";

// Top bar for logged-in pages: app name, who is logged in, and Logout.
export default function Header() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <header className="bg-white shadow-sm">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-3">
        <Link to="/" className="text-xl font-bold text-orange-600">
          Twiggy Genie
        </Link>
        <div className="flex items-center gap-4">
          <Link to="/profile" className="text-sm font-medium text-gray-700 hover:text-orange-600">
            Profile
          </Link>
          <span className="text-sm text-gray-600">{user?.email}</span>
          <Button variant="secondary" onClick={handleLogout}>
            Log out
          </Button>
        </div>
      </div>
    </header>
  );
}
