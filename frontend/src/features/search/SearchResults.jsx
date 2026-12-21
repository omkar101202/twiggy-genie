import Notice from "../../components/ui/Notice.jsx";
import RestaurantGrid from "../restaurants/RestaurantGrid.jsx";

// Restaurant cards for the search, the one-sentence reason when nothing was found, and closed matches.
export default function SearchResults({ data }) {
  return (
    <div className="space-y-8">
      {data.explanation && <Notice kind="warning">{data.explanation}</Notice>}
      {data.results.length > 0 && <RestaurantGrid restaurants={data.results} />}
      {data.closed_matches.length > 0 && (
        <section>
          <h2 className="mb-4 text-lg font-semibold text-gray-500">Closed now</h2>
          <RestaurantGrid restaurants={data.closed_matches} />
        </section>
      )}
    </div>
  );
}
