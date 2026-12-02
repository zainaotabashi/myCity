// Backend: uvicorn backend.main:app --reload  (override with VITE_API_URL)
export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

export async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    ...opts,
    headers: opts.body ? { "Content-Type": "application/json", ...opts.headers } : opts.headers,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return res.json();
}

export const get = (k, fallback = null) => {
  try { return JSON.parse(localStorage.getItem(k)) ?? fallback; } catch { return fallback; }
};
export const set = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };

export const mapsSearch = p =>
  "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(`${p.name} ${p.address || "Charlotte NC"}`);

export function mapsRoute(stops) {
  const q = s => encodeURIComponent(`${s.name} ${s.address || "Charlotte NC"}`);
  let url = `https://www.google.com/maps/dir/?api=1&origin=${q(stops[0])}&destination=${q(stops.at(-1))}`;
  if (stops.length > 2) url += `&waypoints=${stops.slice(1, -1).map(q).join("|")}`;
  return url;
}

// Photos are streamed through the backend so the Google key never reaches the browser.
export const photoURL = (name, w = 500) =>
  name ? `${API}/places/photo?name=${encodeURIComponent(name)}&w=${w}` : null;

// Google place "types" -> myCity category
const CAT_MAP = [["coffee_shop", "Coffee"], ["cafe", "Coffee"], ["tea_house", "Coffee"], ["bakery", "Coffee"],
  ["brunch_restaurant", "Brunch"], ["dessert_shop", "Dessert"], ["ice_cream_shop", "Dessert"], ["candy_store", "Dessert"],
  ["restaurant", "Restaurants"], ["bar", "Nightlife"], ["night_club", "Nightlife"],
  ["shopping_mall", "Shopping"], ["store", "Shopping"], ["park", "Outdoors"], ["museum", "Entertainment"], ["tourist_attraction", "Entertainment"]];
export const inferCategory = (types = []) => (CAT_MAP.find(([t]) => types.includes(t)) || [])[1] || null;

export async function googleSearch(text) {
  const r = await api(`/places/search?query=${encodeURIComponent(text)}`);
  return (r.places || []).map(g => ({
    googlePlaceID: g.id, name: g.displayName?.text, address: g.formattedAddress,
    latitude: g.location?.latitude, longitude: g.location?.longitude,
    category: inferCategory(g.types), photoName: g.photos?.[0]?.name || null,
    price: { PRICE_LEVEL_INEXPENSIVE: 1, PRICE_LEVEL_MODERATE: 2, PRICE_LEVEL_EXPENSIVE: 3, PRICE_LEVEL_VERY_EXPENSIVE: 4 }[g.priceLevel] || null,
  })).filter(g => g.name);
}
