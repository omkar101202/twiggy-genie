import { useEffect, useState } from "react";
import { getProfile } from "../../api/profile.js";
import { searchRestaurants } from "../../api/restaurants.js";

// Loads the profile, then the restaurants that suit it. needsProfile is true for new users.
export function useHomeFeed() {
  const [state, setState] = useState({ loading: true, profile: null, feed: null, error: null, needsProfile: false });

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const { profile } = await getProfile();
        const feed = await searchRestaurants({ limit: 20, dishes_per_restaurant: 3 });
        if (active) setState({ loading: false, profile, feed, error: null, needsProfile: false });
      } catch (error) {
        if (!active) return;
        const needsProfile = error?.code === "PROFILE_NOT_SET";
        setState({ loading: false, profile: null, feed: null, error: needsProfile ? null : error, needsProfile });
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  return state;
}
