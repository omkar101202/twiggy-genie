import { useState } from "react";

// A food photo of fixed size, loaded lazily. If there is no link, or it fails to load,
// shows a coloured block with an icon instead, so a broken image never appears.
export default function FoodImage({ src, alt, icon = "🍽️", className = "", iconClassName = "text-5xl" }) {
  const [failedSrc, setFailedSrc] = useState(null);
  const box = `overflow-hidden bg-gradient-to-br from-orange-100 to-amber-200 ${className}`;

  if (!src || failedSrc === src) {
    return (
      <div role="img" aria-label={alt} className={`flex items-center justify-center ${iconClassName} ${box}`}>
        {icon}
      </div>
    );
  }
  return (
    <div className={box}>
      <img
        src={src}
        alt={alt}
        loading="lazy"
        decoding="async"
        referrerPolicy="no-referrer"
        onError={() => setFailedSrc(src)}
        className="h-full w-full object-cover"
      />
    </div>
  );
}
