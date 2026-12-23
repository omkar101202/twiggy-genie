import Footer from "./Footer.jsx";
import PageShell from "./PageShell.jsx";

// Layout for the login and sign-up pages: no header, the centred card, then the footer.
export default function GuestLayout({ children }) {
  return (
    <div className="flex min-h-screen flex-col bg-orange-50">
      <div className="flex-1">
        <PageShell>{children}</PageShell>
      </div>
      <Footer />
    </div>
  );
}
