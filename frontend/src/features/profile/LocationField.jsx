import { useState } from "react";
import Button from "../../components/ui/Button.jsx";

// Shows which location is used. "Use my location" asks the browser; the default is the city centre.
// The server checks the distance: if it is too far from the city, it keeps the city centre and says so.
export default function LocationField({ city, coords, onChange }) {
  const [message, setMessage] = useState(null);
  const [asking, setAsking] = useState(false);

  function useMyLocation() {
    if (!navigator.geolocation) {
      setMessage("Your browser can't share your location, so we're using the city centre.");
      onChange(null);
      return;
    }
    setAsking(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setAsking(false);
        setMessage(null);
        onChange({ lat: pos.coords.latitude, lng: pos.coords.longitude });
      },
      () => {
        setAsking(false);
        setMessage("Location wasn't shared, so we're using the city centre.");
        onChange(null);
      },
      { timeout: 10000 },
    );
  }

  return (
    <div>
      <p className="block text-sm font-medium text-gray-700">Delivery location</p>
      <p className="mt-1 text-sm text-gray-600">
        {coords
          ? `Your location (${coords.lat.toFixed(4)}, ${coords.lng.toFixed(4)})`
          : `${city || "City"} centre (the average position of its restaurants)`}
      </p>
      <div className="mt-2 flex gap-2">
        <Button type="button" variant="secondary" onClick={useMyLocation} disabled={asking || !city}>
          {asking ? "Asking the browser…" : "Use my location"}
        </Button>
        {coords && (
          <Button type="button" variant="secondary" onClick={() => onChange(null)}>
            Use city centre
          </Button>
        )}
      </div>
      {message && <p className="mt-2 text-sm text-amber-700">{message}</p>}
    </div>
  );
}
