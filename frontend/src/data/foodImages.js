// Food photos from Pexels (free to use), for illustration only. The dataset has no pictures.
// Every link was checked to load, and veg dishes only ever get veg photos:
// - each dish name below has a photo that matches its diet (veg, egg or non-veg);
// - cuisine photos are veg, except Seafood, whose dishes all have their own photo,
//   because a dish without its own photo falls back to its cuisine's first photo.
// An empty or failing link shows the coloured block with an icon instead.

const pexels = (id) => `https://images.pexels.com/photos/${id}/pexels-photo-${id}.jpeg?auto=compress&cs=tinysrgb&w=600`;

export const CUISINE_PHOTOS = {
  "South Indian": [pexels(12392915), pexels(31199041), pexels(37421009)],
  "North Indian": [pexels(11188417), pexels(19834445), pexels(11818239)],
  Chinese: [pexels(28674530), pexels(29631468), pexels(3926124)],
  Biryani: [pexels(12669168), pexels(9609859), pexels(9609865)],
  "Street Food": [pexels(5410400), pexels(13063312), pexels(35213277)],
  Seafood: [pexels(36608306), pexels(15059057), pexels(35267272)],
  Healthy: [pexels(8895212), pexels(6363501), pexels(20395267)],
  Desserts: [pexels(15014918), pexels(40288986), pexels(5865648)],
};

// Keyed by the dish name without its bracketed suffix, so "Dal Makhani (Combo)" uses "Dal Makhani".
export const DISH_PHOTOS = {
  // Seafood
  "Crab Masala": pexels(36608306),
  "Fish Fry": pexels(35267272),
  "Prawn Curry": pexels(15059057),
  "Veg Thali": pexels(32797056),
  // Healthy
  "Grilled Chicken Bowl": pexels(2059150),
  "Millet Khichdi": pexels(6363501),
  "Sprouts Chaat": pexels(14637620),
  "Paneer Tikka Salad": pexels(20395267),
  "Quinoa Salad": pexels(8895212),
  // Biryani
  "Hyderabadi Chicken Biryani": pexels(4224304),
  "Veg Dum Biryani": pexels(12669168),
  "Egg Biryani": pexels(31537385),
  "Paneer Biryani": pexels(9609859),
  "Mutton Biryani": pexels(9609856),
  // Desserts
  "Gulab Jamun": pexels(15014918),
  Rasmalai: "",
  "Chocolate Brownie": pexels(5773862),
  "Fruit Custard": pexels(40288986),
  "Peanut Chikki": pexels(5865648),
  // South Indian
  "Mysore Masala Dosa": pexels(20422138),
  "Masala Dosa": pexels(12392915),
  "Rava Upma": pexels(20408458),
  "Medu Vada": pexels(37421009),
  "Lemon Rice": "",
  "Chettinad Chicken": pexels(10810653),
  "Idli Sambar": pexels(31199041),
  // Chinese
  "Veg Manchurian": pexels(28674530),
  "Veg Hakka Noodles": pexels(2764905),
  "Chilli Paneer": pexels(29631468),
  "Schezwan Fried Rice": pexels(3926124),
  "Kung Pao Chicken": pexels(30708204),
  "Egg Fried Rice": pexels(28503595),
  // Street Food
  "Bhel Puri": pexels(35213277),
  "Pav Bhaji": pexels(5410400),
  Dabeli: "",
  "Vada Pav": pexels(17433353),
  "Chicken Kathi Roll": pexels(29173104),
  "Pani Puri": pexels(13063312),
  // North Indian
  "Jeera Rice": pexels(28674713),
  "Paneer Butter Masala": pexels(11188417),
  "Dal Makhani": pexels(19834445),
  "Kadai Paneer": pexels(12737799),
  "Chole Bhature": pexels(11818239),
  "Aloo Paratha": pexels(40262799),
  "Butter Chicken": pexels(37295815),
  "Rogan Josh": pexels(30203309),
};

// Same restaurant id -> same photo, every time.
function pick(list, id) {
  let h = 0;
  for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return list[h % list.length];
}

export function restaurantPhoto(restaurant) {
  const list = CUISINE_PHOTOS[restaurant.cuisine] ?? [];
  return list.length ? pick(list, restaurant.id) : "";
}

const baseName = (name) => name.replace(/\s*\(.*\)\s*$/, "").trim();

export function dishPhoto(dish, cuisine) {
  return DISH_PHOTOS[baseName(dish.name)] || CUISINE_PHOTOS[cuisine]?.[0] || "";
}

// Smaller copy for thumbnails.
export const resized = (url, width) => (url ? url.replace(/([?&])w=\d+/, `$1w=${width}`) : "");
