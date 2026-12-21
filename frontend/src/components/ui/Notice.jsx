const STYLES = {
  info: "bg-blue-50 text-blue-800",
  success: "bg-green-50 text-green-800",
  warning: "bg-amber-50 text-amber-800",
};

// A short coloured message box for information that is not an error.
export default function Notice({ kind = "info", children }) {
  if (!children) return null;
  return <p className={`rounded-lg p-3 text-sm ${STYLES[kind]}`}>{children}</p>;
}
