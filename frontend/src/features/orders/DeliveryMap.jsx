import { useEffect, useState } from "react";

// A small drawn map of the delivery: the restaurant (🍽️), your address (🏠) and the rider (🛵).
// It is a sketch, not a real map: no map service and no outside calls. The two pins keep their real
// direction from each other but are always drawn a set distance apart, joined by a dotted curve.
// The rider waits at the restaurant until the order is out for delivery, then moves by the time left,
// and reaches home when it is delivered. The status itself always comes from the server.

const W = 320;
const H = 170;
const PAD = 34;
const TICK_MS = 3000;

// The two pins: centred, in the real compass direction, as far apart as the box allows.
function pinsOf(map) {
  const { restaurant: a, delivery: b } = map;
  const east = (b.lng - a.lng) * Math.cos((((a.lat + b.lat) / 2) * Math.PI) / 180);
  const north = b.lat - a.lat;
  const angle = east === 0 && north === 0 ? 0 : Math.atan2(-north, east); // screen y grows downwards
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const r = Math.min(
    Math.abs(cos) > 1e-6 ? (W / 2 - PAD) / Math.abs(cos) : Infinity,
    Math.abs(sin) > 1e-6 ? (H / 2 - PAD) / Math.abs(sin) : Infinity,
  );
  return {
    from: { x: W / 2 - cos * r, y: H / 2 - sin * r },
    to: { x: W / 2 + cos * r, y: H / 2 + sin * r },
  };
}

// The bend of the dotted route: a point to one side of the straight line.
function bendOf(from, to) {
  const mx = (from.x + to.x) / 2;
  const my = (from.y + to.y) / 2;
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const len = Math.hypot(dx, dy) || 1;
  const off = Math.min(28, len / 4);
  return { x: mx - (dy / len) * off, y: my + (dx / len) * off };
}

const along = (p0, c, p1, t) => ({
  x: (1 - t) ** 2 * p0.x + 2 * (1 - t) * t * c.x + t ** 2 * p1.x,
  y: (1 - t) ** 2 * p0.y + 2 * (1 - t) * t * c.y + t ** 2 * p1.y,
});

const atOf = (timeline, status) => {
  const step = timeline.find((t) => t.status === status);
  return step ? new Date(step.at).getTime() : null;
};

// How far the rider is, from 0 (at the restaurant) to 1 (at your door).
function progressOf(order, now) {
  if (order.status === "DELIVERED") return 1;
  if (order.status !== "OUT_FOR_DELIVERY") return 0;
  const start = atOf(order.timeline, "OUT_FOR_DELIVERY");
  const end = atOf(order.timeline, "DELIVERED");
  if (!start || !end || end <= start) return 0.5;
  return Math.min(0.97, Math.max(0.03, (now - start) / (end - start)));
}

function useNow(running) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => setNow(Date.now()), TICK_MS);
    return () => clearInterval(timer);
  }, [running]);
  return now;
}

// Fixed light "streets" behind the pins, so it reads as a map.
function Streets() {
  const lines = [];
  for (let x = 20; x < W; x += 46) lines.push(<line key={`v${x}`} x1={x} y1={0} x2={x + 14} y2={H} />);
  for (let y = 18; y < H; y += 38) lines.push(<line key={`h${y}`} x1={0} y1={y} x2={W} y2={y - 8} />);
  return (
    <g stroke="#ffffff" strokeWidth="5" strokeLinecap="round" opacity="0.9">
      {lines}
    </g>
  );
}

function Pin({ at, icon, label }) {
  return (
    <g>
      <circle cx={at.x} cy={at.y} r="15" fill="#ffffff" stroke="#ea580c" strokeWidth="2" />
      <text x={at.x} y={at.y + 5} textAnchor="middle" fontSize="15">
        {icon}
      </text>
      <text x={at.x} y={at.y + 29} textAnchor="middle" fontSize="10" fill="#374151" fontWeight="600">
        {label}
      </text>
    </g>
  );
}

export default function DeliveryMap({ order }) {
  const moving = order.status === "OUT_FOR_DELIVERY";
  const now = useNow(moving);
  if (!order.map || order.status === "CANCELLED") return null;

  const { from, to } = pinsOf(order.map);
  const bend = bendOf(from, to);
  const t = progressOf(order, now);
  const rider = along(from, bend, to, t);
  const route = `M ${from.x} ${from.y} Q ${bend.x} ${bend.y} ${to.x} ${to.y}`;
  const delivered = order.status === "DELIVERED";

  return (
    <figure className="overflow-hidden rounded-xl border border-gray-200">
      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full bg-[#eef1ec]" role="img"
        aria-label={`Sketch of the route from ${order.restaurant.name} to your address`}>
        <rect x="200" y="112" width="70" height="40" rx="8" fill="#d9ead3" />
        <rect x="34" y="20" width="56" height="30" rx="8" fill="#d9ead3" />
        <Streets />
        <path d={route} fill="none" stroke="#ea580c" strokeWidth="3" strokeDasharray="2 7" strokeLinecap="round" />
        <Pin at={from} icon="🍽️" label="Restaurant" />
        <Pin at={to} icon="🏠" label="You" />
        {!delivered && (
          <g style={{ transform: `translate(${rider.x}px, ${rider.y}px)`, transition: "transform 2.5s linear" }}>
            <circle r="13" fill="#ea580c" />
            <text y="5" textAnchor="middle" fontSize="14">
              🛵
            </text>
          </g>
        )}
      </svg>
      <figcaption className="flex items-center justify-between gap-2 bg-white px-3 py-2 text-xs text-gray-500">
        <span>
          {delivered ? "Delivered" : moving ? "On the way" : "Rider waits at the restaurant"} · about{" "}
          {order.map.distance_km} km
        </span>
        <span>Route is approximate</span>
      </figcaption>
    </figure>
  );
}
