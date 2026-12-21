// A picture for each cuisine, since the dataset has no photos.
const ICONS = {
  "south indian": "🥞",
  "north indian": "🍛",
  biryani: "🍚",
  chinese: "🥡",
  "street food": "🌮",
  seafood: "🦐",
  healthy: "🥗",
  desserts: "🍨",
  sweets: "🍮",
  pizza: "🍕",
  burgers: "🍔",
  cafe: "☕",
  mughlai: "🍢",
};

export function cuisineIcon(cuisine) {
  return ICONS[(cuisine || "").toLowerCase()] ?? "🍽️";
}
