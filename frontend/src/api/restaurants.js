import { request } from "./client.js";

// Builds ?a=1&b=2, skipping empty values and repeating list keys (exclude_allergens=a&exclude_allergens=b).
function queryString(params) {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, v));
    else if (value !== "" && value !== null && value !== undefined && value !== false) qs.append(key, value);
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export const searchRestaurants = (filters) => request(`/api/restaurants${queryString(filters)}`);

export const getMenu = (restaurantId, excludeAllergens = []) =>
  request(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu${queryString({ exclude_allergens: excludeAllergens })}`);
