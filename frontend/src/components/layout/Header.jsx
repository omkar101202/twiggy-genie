import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../features/auth/useAuth.js";
import Button from "../ui/Button.jsx";
import CartButton from "../../features/cart/CartButton.jsx";
import HeaderSearch from "./HeaderSearch.jsx";

// Top bar for logged-in pages: logo, search box, Genie, cart, my orders, profile, who is logged in, and Logout.
export default function Header() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <header className="sticky top-0 z-10 bg-white shadow-sm">
      <div className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3">
        <Link to="/" className="shrink-0 text-xl font-bold text-orange-600">
          Twiggy Genie
        </Link>
        <div className="flex flex-1 justify-center">
          <HeaderSearch />
        </div>
        <div className="flex shrink-0 items-center gap-5">
          <Link
            to="/genie"
            className="rounded-full bg-orange-50 px-3 py-1 text-sm font-semibold text-orange-700 hover:bg-orange-100"
          >
            🧞 Genie
          </Link>
          <CartButton />
          <Link to="/orders" className="text-sm font-medium text-gray-700 hover:text-orange-600">
            My orders
          </Link>
          <Link to="/profile" className="text-sm font-medium text-gray-700 hover:text-orange-600">
            Profile
          </Link>
          <span className="hidden text-sm text-gray-500 md:inline">{user?.email}</span>
          <Button variant="secondary" onClick={handleLogout}>
            Log out
          </Button>
        </div>
      </div>
    </header>
  );
}
