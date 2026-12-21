// The search lives in the page address (/search?query=...&cuisine=...), so the header box,
// the cuisine chips and the filters all lead to the same page, and refresh keeps the search.

export const FILTER_KEYS = [
  "cuisine",
  "veg_only",
  "max_price",
  "min_rating",
  "max_eta_minutes",
  "min_spice",
  "max_spice",
  "extra_allergens",
];

export const EMPTY_FILTERS = Object.fromEntries(FILTER_KEYS.map((k) => [k, k === "veg_only" ? false : ""]));

// Address -> form values.
export function filtersFromUrl(params) {
  const f = { ...EMPTY_FILTERS };
  for (const k of FILTER_KEYS) {
    const v = params.get(k);
    if (v !== null) f[k] = k === "veg_only" ? v === "true" : v;
  }
  return f;
}

// Form values -> address, keeping the typed search text.
export function urlFromFilters(query, f) {
  const p = new URLSearchParams();
  if (query) p.set("query", query);
  for (const k of FILTER_KEYS) {
    const v = typeof f[k] === "string" ? f[k].trim() : f[k];
    if (v === true) p.set(k, "true");
    else if (v) p.set(k, v);
  }
  return p;
}

// Address -> API parameters. Extra allergens become a list.
export function apiParamsFromUrl(params) {
  const { extra_allergens, ...rest } = filtersFromUrl(params);
  return {
    ...rest,
    query: params.get("query") ?? "",
    exclude_allergens: extra_allergens.split(",").map((s) => s.trim()).filter(Boolean),
  };
}
