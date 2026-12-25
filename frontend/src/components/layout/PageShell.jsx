// The content area shared by every logged-in screen: wide enough for a grid of cards.
// fill: on a phone (under 768px only), no padding and the content fills the space left (the Genie page).
const FILL = " max-md:flex max-md:min-h-0 max-md:w-full max-md:flex-1 max-md:flex-col max-md:p-0";

export default function PageShell({ children, fill = false }) {
  return <main className={`mx-auto max-w-6xl px-6 py-8${fill ? FILL : ""}`}>{children}</main>;
}
