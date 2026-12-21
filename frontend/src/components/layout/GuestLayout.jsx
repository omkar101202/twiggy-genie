import PageShell from "./PageShell.jsx";

// Layout for the login and sign-up pages: no header, just the centred card.
export default function GuestLayout({ children }) {
  return (
    <div className="min-h-screen bg-orange-50">
      <PageShell>{children}</PageShell>
    </div>
  );
}
