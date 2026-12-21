// The centred content area shared by every screen.
export default function PageShell({ children }) {
  return <main className="flex items-start justify-center p-6 pt-16">{children}</main>;
}
