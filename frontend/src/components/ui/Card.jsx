// A white centred panel. Pass a max-w-* class to change its width (default max-w-md).
export default function Card({ children, className = "" }) {
  const width = /\bmax-w-/.test(className) ? "" : "max-w-md";
  return <div className={`mx-auto w-full rounded-2xl bg-white p-8 shadow ${width} ${className}`}>{children}</div>;
}
