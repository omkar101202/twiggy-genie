// The page background and centred content area shared by every screen.
export default function PageShell({ children }) {
  return <main className="min-h-screen bg-orange-50 flex items-center justify-center p-6">{children}</main>;
}
