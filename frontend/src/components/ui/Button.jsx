const STYLES = {
  primary: "bg-orange-600 text-white hover:bg-orange-700",
  secondary: "bg-white text-gray-700 border border-gray-300 hover:bg-gray-50",
  danger: "bg-red-600 text-white hover:bg-red-700",
  dangerOutline: "bg-white text-red-700 border border-red-300 hover:bg-red-50",
};

export default function Button({ variant = "primary", className = "", ...props }) {
  return (
    <button
      className={`rounded-lg px-4 py-2 font-medium transition disabled:opacity-60 ${STYLES[variant]} ${className}`}
      {...props}
    />
  );
}
