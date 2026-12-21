import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { searchRestaurants } from "../../api/restaurants.js";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import SearchFilters from "./SearchFilters.jsx";
import SearchResults from "./SearchResults.jsx";
import { apiParamsFromUrl, EMPTY_FILTERS, filtersFromUrl, urlFromFilters } from "./searchParams.js";

function heading(query, cuisine, city) {
  const where = city ? ` in ${city}` : "";
  if (query) return `Results for “${query}”${where}`;
  if (cuisine) return `${cuisine}${where}`;
  return `All restaurants${where}`;
}

// Search results for the text typed in the header, narrowed by the filters. Runs again when the address changes.
export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const [state, setState] = useState({ busy: true, data: null, error: null });
  const key = params.toString();
  const query = params.get("query") ?? "";

  useEffect(() => {
    let active = true;
    setState((s) => ({ ...s, busy: true, error: null }));
    searchRestaurants(apiParamsFromUrl(new URLSearchParams(key)))
      .then((data) => active && setState({ busy: false, data, error: null }))
      .catch((error) => active && setState({ busy: false, data: null, error }));
    return () => {
      active = false;
    };
  }, [key]);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">{heading(query, params.get("cuisine"), state.data?.city)}</h1>
      <SearchFilters
        key={key}
        initial={filtersFromUrl(params)}
        busy={state.busy}
        onApply={(f) => setParams(urlFromFilters(query, f))}
        onClear={() => setParams(urlFromFilters(query, EMPTY_FILTERS))}
      />
      {state.busy && <Loading text="Searching…" />}
      <ErrorMessage error={state.error} />
      {state.error?.code === "PROFILE_NOT_SET" && (
        <Link to="/profile" className="inline-block text-orange-600 hover:underline">
          Set up your profile
        </Link>
      )}
      {state.data && !state.busy && <SearchResults data={state.data} />}
    </div>
  );
}
