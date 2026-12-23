import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../features/auth/useAuth.js";
import { useCart } from "../../features/cart/useCart.js";
import HeaderSearch from "./HeaderSearch.jsx";

// On a phone the header shows only the logo and ☰. This opens one simple menu: search, Genie, Cart (with
// its count), My orders, Profile and Log out. It closes when a page opens.
export default function MobileMenu() {
  const { user, logout } = useAuth();
  const { cart } = useCart();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const [open, setOpen] = useState(false);
  const count = cart?.item_count ?? 0;

  useEffect(() => setOpen(false), [pathname, search]);

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const item = "block rounded-lg px-3 py-2.5 text-sm font-medium text-gray-700 hover:bg-orange-50";
  return (
    <div className="md:hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={open ? "Close menu" : "Open menu"}
        className="relative flex h-9 w-9 items-center justify-center rounded-full text-xl text-gray-700 hover:bg-orange-50"
      >
        {open ? "✕" : "☰"}
        {!open && count > 0 && (
          <span className="absolute -right-1 -top-1 rounded-full bg-orange-600 px-1.5 text-[10px] font-bold text-white">{count}</span>
        )}
      </button>
      {open && (
        <nav className="absolute inset-x-0 top-full z-30 space-y-1 border-t border-gray-100 bg-white px-4 pb-4 pt-3 shadow-lg">
          <div className="pb-2"><HeaderSearch /></div>
          <Link to="/genie" className={item}>🧞 Genie</Link>
          <Link to="/cart" className={item}>🛒 Cart{count > 0 ? ` (${count})` : ""}</Link>
          <Link to="/orders" className={item}>📦 My orders</Link>
          <Link to="/profile" className={item}>👤 Profile</Link>
          <p className="truncate px-3 pt-2 text-xs text-gray-400">{user?.email}</p>
          <button type="button" onClick={handleLogout} className={`${item} w-full text-left`}>Log out</button>
        </nav>
      )}
    </div>
  );
}
