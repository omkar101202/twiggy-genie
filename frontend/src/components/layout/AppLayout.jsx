import ActiveOrderBar from "../../features/orders/ActiveOrderBar.jsx";
import Footer from "./Footer.jsx";
import Header from "./Header.jsx";
import PageShell from "./PageShell.jsx";

// Layout for logged-in pages: the header on top, the page content, the footer, and the active order bar
// at the bottom while an order is on its way (not on the order page itself).
export default function AppLayout({ children }) {
  return (
    <div className="flex min-h-screen flex-col bg-orange-50">
      <Header />
      <div className="flex-1">
        <PageShell>{children}</PageShell>
      </div>
      <Footer />
      <ActiveOrderBar />
    </div>
  );
}
