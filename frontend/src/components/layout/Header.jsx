import { Link } from "react-router-dom";
import CartButton from "../../features/cart/CartButton.jsx";
import HeaderSearch from "./HeaderSearch.jsx";
import MobileMenu from "./MobileMenu.jsx";
import ProfileMenu from "./ProfileMenu.jsx";

// Top bar for logged-in pages: logo, search box, Genie, cart icon with its count, and the round profile
// icon (its menu has the email, Profile, My orders and Log out). On a phone: the logo and one menu.
export default function Header() {
  return (
    <header className="sticky top-0 z-20 bg-white shadow-sm">
      <div className="relative mx-auto flex max-w-6xl items-center gap-4 px-4 py-2.5 sm:px-6">
        <Link to="/" className="shrink-0 text-xl font-bold text-orange-600">
          Twiggy Genie
        </Link>
        <div className="hidden flex-1 justify-center md:flex">
          <HeaderSearch />
        </div>
        <div className="ml-auto hidden shrink-0 items-center gap-3 md:flex">
          <Link
            to="/genie"
            className="rounded-full bg-orange-50 px-3 py-1.5 text-sm font-semibold text-orange-700 hover:bg-orange-100"
          >
            🧞 Genie
          </Link>
          <CartButton />
          <ProfileMenu />
        </div>
        <div className="ml-auto md:hidden">
          <MobileMenu />
        </div>
      </div>
    </header>
  );
}
