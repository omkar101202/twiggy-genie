import { useLocation } from "react-router-dom";
import ActiveOrderBar from "../../features/orders/ActiveOrderBar.jsx";
import Footer from "./Footer.jsx";
import Header from "./Header.jsx";
import PageShell from "./PageShell.jsx";

// Layout for logged-in pages: the header on top, the page content, the footer, and the active order bar
// at the bottom while an order is on its way (not on the order page itself).
// On a phone (under 768px, the max-md: classes) the Genie page is one screen tall: header, the chat
// filling the rest, no footer and no order bar (the chat's order card follows the order). Every class
// that does this is phone-only, so wider screens are exactly as before.
export default function AppLayout({ children }) {
  const genie = useLocation().pathname === "/genie";
  const phoneChat = genie ? " max-md:h-[var(--chat-height,100dvh)] max-md:min-h-0 max-md:overflow-hidden" : "";
  return (
    <div className={`flex min-h-screen flex-col bg-orange-50${phoneChat}`}>
      <Header />
      <div className={`flex-1${genie ? " max-md:flex max-md:min-h-0 max-md:flex-col" : ""}`}>
        <PageShell fill={genie}>{children}</PageShell>
      </div>
      {genie ? (
        <div className="max-md:hidden">
          <Footer />
          <ActiveOrderBar />
        </div>
      ) : (
        <>
          <Footer />
          <ActiveOrderBar />
        </>
      )}
    </div>
  );
}
