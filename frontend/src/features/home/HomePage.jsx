import { getHealth } from "../../api/health.js";
import { useApi } from "../../hooks/useApi.js";
import Card from "../../components/ui/Card.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import CatalogueStats from "./CatalogueStats.jsx";
import ProfilePrompt from "./ProfilePrompt.jsx";

export default function HomePage() {
  const { loading, data, error } = useApi(getHealth);

  return (
    <Card className="text-center">
      <h1 className="text-3xl font-bold text-orange-600">Twiggy Genie</h1>
      <p className="mt-1 text-gray-500">Food ordering with a helpful genie</p>
      <div className="mt-6">
        {loading && <Loading text="Checking the kitchen…" />}
        {data && <CatalogueStats restaurants={data.restaurants} dishes={data.dishes} />}
        <ErrorMessage error={error} />
      </div>
      <div className="mt-6">
        <ProfilePrompt />
      </div>
    </Card>
  );
}
