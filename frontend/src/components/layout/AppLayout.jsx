import Header from "./Header.jsx";
import PageShell from "./PageShell.jsx";

// Layout for logged-in pages: the header on top, the page content below.
export default function AppLayout({ children }) {
  return (
    <div className="min-h-screen bg-orange-50">
      <Header />
      <PageShell>{children}</PageShell>
    </div>
  );
}
