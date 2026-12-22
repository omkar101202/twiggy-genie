// What was ordered and the total (no fees).
export default function OrderItems({ order }) {
  return (
    <>
      <ul className="space-y-1 text-sm">
        {order.items.map((i) => (
          <li key={i.dish_id} className="flex justify-between gap-4">
            <span>
              {i.quantity} × {i.name}
            </span>
            <span>₹{i.line_total}</span>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex justify-between border-t pt-2 font-semibold">
        <span>Total (no fees)</span>
        <span>₹{order.total}</span>
      </div>
    </>
  );
}
