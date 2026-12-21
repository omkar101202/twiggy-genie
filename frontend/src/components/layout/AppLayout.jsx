import Footer from "./Footer.jsx";
import Header from "./Header.jsx";
import PageShell from "./PageShell.jsx";

// Layout for logged-in pages: the header on top, the page content, then the footer.
export default function AppLayout({ children }) {
  return (
    <div className="min-h-screen bg-orange-50">
      <Header />
      <PageShell>{children}</PageShell>
      <Footer />
    </div>
  );
}
