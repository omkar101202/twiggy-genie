import { useCallback } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getMenu } from "../../api/restaurants.js";
import Badge from "../../components/ui/Badge.jsx";
import Card from "../../components/ui/Card.jsx";
import FoodImage from "../../components/ui/FoodImage.jsx";
import { restaurantPhoto } from "../../data/foodImages.js";
import { cuisineIcon } from "../restaurants/cuisineIcon.js";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import Notice from "../../components/ui/Notice.jsx";
import { useApi } from "../../hooks/useApi.js";
import DishRow from "./DishRow.jsx";

// Every dish of one restaurant, each marked OK or blocked for this user.
export default function MenuPage() {
  const { id } = useParams();
  const load = useCallback(() => getMenu(id), [id]);
  const { loading, data: menu, error } = useApi(load);
  const navigate = useNavigate();
  const back = () => (window.history.length > 1 ? navigate(-1) : navigate("/"));

  return (
    <Card className="max-w-2xl">
      <button type="button" onClick={back} className="text-sm text-orange-600 hover:underline">
        ← Back
      </button>
      {loading && <Loading />}
      <ErrorMessage error={error} />
      {menu && (
        <>
          <FoodImage
            src={restaurantPhoto(menu)}
            alt={`${menu.cuisine} food at ${menu.name}`}
            icon={cuisineIcon(menu.cuisine)}
            className={`mt-3 h-48 w-full rounded-xl ${menu.is_open ? "" : "grayscale"}`}
          />
          <div className="mt-4 flex items-center gap-2">
            <h1 className="text-2xl font-bold text-gray-900">{menu.name}</h1>
            {!menu.is_open && <Badge color="red">Closed</Badge>}
          </div>
          <p className="text-sm text-gray-500">
            {menu.cuisine} · ★ {menu.rating} · {menu.distance_km} km away · hours {menu.open_hours}
          </p>
          {menu.outside_city && (
            <div className="mt-3">
              <Notice kind="warning">This restaurant is in {menu.city}, outside your delivery city.</Notice>
            </div>
          )}
          <ul className="mt-4 divide-y divide-gray-100">
            {menu.dishes.map((d) => (
              <DishRow key={d.id} dish={d} cuisine={menu.cuisine} />
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}
