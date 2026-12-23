import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../features/auth/useAuth.js";

// The round profile icon in the header. Clicking it opens: the email, Profile, My orders, Log out.
// Closes on a click outside, on Escape, or after choosing an item.
export default function ProfileMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const initial = (user?.email?.[0] ?? "?").toUpperCase();

  useEffect(() => {
    if (!open) return undefined;
    const onClick = (e) => !box.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function handleLogout() {
    setOpen(false);
    await logout();
    navigate("/login", { replace: true });
  }

  const item = "block w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-orange-50 hover:text-orange-700";
  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Your account"
        title="Your account"
        className="flex h-9 w-9 items-center justify-center rounded-full bg-orange-600 text-sm font-bold text-white hover:bg-orange-700"
      >
        {initial}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-30 mt-2 w-56 overflow-hidden rounded-xl border border-gray-100 bg-white py-1 shadow-lg">
          <p className="truncate border-b border-gray-100 px-4 py-2 text-xs text-gray-500">{user?.email}</p>
          <Link role="menuitem" to="/profile" className={item} onClick={() => setOpen(false)}>Profile</Link>
          <Link role="menuitem" to="/orders" className={item} onClick={() => setOpen(false)}>My orders</Link>
          <button role="menuitem" type="button" className={item} onClick={handleLogout}>Log out</button>
        </div>
      )}
    </div>
  );
}
