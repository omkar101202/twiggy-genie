// Friendly words and colours for each order status. The status itself always comes from the server.
export const STATUS_INFO = {
  PLACED: { label: "Order placed", icon: "🧾", tone: "bg-blue-100 text-blue-800" },
  ACCEPTED: { label: "Restaurant accepted", icon: "👍", tone: "bg-indigo-100 text-indigo-800" },
  PREPARING: { label: "Being prepared", icon: "👨‍🍳", tone: "bg-amber-100 text-amber-800" },
  OUT_FOR_DELIVERY: { label: "Out for delivery", icon: "🛵", tone: "bg-orange-100 text-orange-800" },
  DELIVERED: { label: "Delivered", icon: "✅", tone: "bg-green-100 text-green-800" },
  CANCELLED: { label: "Cancelled", icon: "✖️", tone: "bg-gray-200 text-gray-700" },
};

export const isFinished = (status) => status === "DELIVERED" || status === "CANCELLED";

export const timeOf = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
