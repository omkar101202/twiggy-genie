// The content area shared by every logged-in screen: wide enough for a grid of cards.
export default function PageShell({ children }) {
  return <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>;
}
