import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import Notice from "../../components/ui/Notice.jsx";
import RestaurantGrid from "../restaurants/RestaurantGrid.jsx";
import CuisineChips from "./CuisineChips.jsx";
import DeliveryBar from "./DeliveryBar.jsx";
import ProfileSetupCard from "./ProfileSetupCard.jsx";
import { useHomeFeed } from "./useHomeFeed.js";

// The home feed: where we deliver, cuisines, and restaurant cards with dishes that suit the user.
export default function HomePage() {
  const { loading, profile, feed, error, needsProfile } = useHomeFeed();

  if (loading) return <Loading text="Finding restaurants near you…" />;
  if (needsProfile) return <ProfileSetupCard />;
  if (error) return <ErrorMessage error={error} />;

  return (
    <div className="space-y-8">
      <DeliveryBar profile={profile} />
      <CuisineChips restaurants={[...feed.results, ...feed.closed_matches]} />
      <section>
        <h2 className="mb-4 text-xl font-bold text-gray-900">Restaurants in {feed.city}</h2>
        {feed.explanation && <Notice kind="warning">{feed.explanation}</Notice>}
        <RestaurantGrid restaurants={feed.results} />
      </section>
      {feed.closed_matches.length > 0 && (
        <section>
          <h2 className="mb-4 text-lg font-semibold text-gray-500">Closed now</h2>
          <RestaurantGrid restaurants={feed.closed_matches} />
        </section>
      )}
    </div>
  );
}
