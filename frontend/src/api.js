// All calls to the DineWise backend live here.
// The Vite dev server forwards /api to FastAPI (see vite.config.js).

const TOKEN_KEY = "dinewise_token";

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Private mode: the login just lasts until the page is closed.
  }
}

async function request(path, { method = "GET", body, params } = {}) {
  let url = "/api" + path;
  if (params) {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") search.set(key, value);
    }
    const text = search.toString();
    if (text) url += "?" + text;
  }
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the server. Is the backend running?", 0);
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    let message = `Something went wrong (${response.status})`;
    if (!data && response.status >= 500) {
      message = "Cannot reach the backend. Is the API running on port 8000?";
    }
    if (data && typeof data.detail === "string") message = data.detail;
    else if (data && Array.isArray(data.detail)) message = data.detail.map((d) => d.msg).join(", ");
    throw new ApiError(message, response.status);
  }
  return data;
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export const api = {
  aiStatus: () => request("/ai/status"),
  conversations: () => request("/ai/conversations"),
  conversation: (id) => request(`/ai/conversations/${id}`),
  updateConversation: (id, body) => request(`/ai/conversations/${id}`, { method: "PATCH", body }),
  deleteConversation: (id) => request(`/ai/conversations/${id}`, { method: "DELETE" }),
  deepDiveStatus: () => request("/ai/deep-dive/status"),
  savedDeepDives: (ids) => request("/ai/deep-dive/saved", { params: { ids: ids.join(",") } }),
  myDeepDives: () => request("/ai/deep-dives"),
  laterPlaces: () => request("/ai/later"),
  searchAddress: (q) => request("/geo/search", { params: { q } }),
  search: (params) => request("/restaurants", { params }),
  categories: () => request("/restaurants/categories"),
  nearby: (params) => request("/restaurants/nearby", { params }),
  compare: (params) => request("/restaurants/compare", { params }),
  restaurant: (id) => request(`/restaurants/${encodeURIComponent(id)}`),
  reviews: (id) => request(`/restaurants/${encodeURIComponent(id)}/reviews`),
  google: (id) => request(`/restaurants/${encodeURIComponent(id)}/google`),
  writeReview: (id, body) =>
    request(`/restaurants/${encodeURIComponent(id)}/reviews`, { method: "POST", body }),
  highlights: () => request("/reviews/highlights"),
  recentReviews: (limit = 30) => request("/reviews/recent", { params: { limit } }),
  register: (body) => request("/auth/register", { method: "POST", body }),
  login: (body) => request("/auth/login", { method: "POST", body }),
  me: () => request("/auth/me"),
  collection: () => request("/me/collection"),
  save: (id) => request(`/me/collection/${encodeURIComponent(id)}`, { method: "PUT" }),
  unsave: (id) => request(`/me/collection/${encodeURIComponent(id)}`, { method: "DELETE" }),
  deleteReview: (id) => request(`/restaurants/${encodeURIComponent(id)}/reviews`, { method: "DELETE" }),
  myReviews: () => request("/me/reviews"),
  promotions: (id) => request(`/restaurants/${encodeURIComponent(id)}/promotions`),
  notifications: () => request("/me/notifications"),
  markNotificationsSeen: () => request("/me/notifications/seen", { method: "POST" }),
  reserve: (id, body) =>
    request(`/restaurants/${encodeURIComponent(id)}/reservations`, { method: "POST", body }),
  myReservations: () => request("/me/reservations"),
  cancelReservation: (reservationId) =>
    request(`/me/reservations/${reservationId}/cancel`, { method: "POST" }),
};

// Tell the bell in the header to load notifications again (after saving a place, etc.).
export function refreshNotifications() {
  window.dispatchEvent(new Event("dinewise:notifications"));
}

// Places the user can pick on the map (no GPS needed for the demo).
export const PLACES = [
  { name: "NYU Tandon (MetroTech)", latitude: 40.6942, longitude: -73.9866 },
  { name: "Brooklyn Bridge Park", latitude: 40.7003, longitude: -73.9967 },
  { name: "Barclays Center", latitude: 40.6826, longitude: -73.9754 },
  { name: "Brooklyn Heights", latitude: 40.6959, longitude: -73.9937 },
];
export const DEFAULT_PLACE = PLACES[0];

// What the $ signs mean on DineWise. Same rule as price_from_amount() in the backend:
// the level comes from the median price per person that reviewers reported.
export const PRICE_LEVELS = [
  { level: 1, signs: "$", range: "up to $15", short: "≤$15" },
  { level: 2, signs: "$$", range: "$16 to $30", short: "$16–30" },
  { level: 3, signs: "$$$", range: "$31 to $60", short: "$31–60" },
  { level: 4, signs: "$$$$", range: "over $60", short: "$60+" },
];

// "$$ · ~$22" when reviewers reported prices. With no reports, the level is only a guess
// from the type of food, so we say so and show that level's range: "$$ · est. $16–30".
export function priceText(restaurant) {
  if (!restaurant?.price) return "";
  if (restaurant.price_per_person) return `${restaurant.price} · ~$${restaurant.price_per_person}`;
  const level = PRICE_LEVELS.find((p) => p.signs === restaurant.price);
  return level ? `${restaurant.price} · est. ${level.short}` : `${restaurant.price} · est.`;
}

export function formatDistance(km) {
  if (km === null || km === undefined) return "";
  if (km < 1) return `${Math.round(km * 1000)} m`;
  return `${km.toFixed(1)} km`;
}

export function photoUrl(url, width = 900) {
  if (!url) return null;
  return url.replace(/w=\d+/, `w=${width}`);
}

// ---------- Ask DineWise (AI search) ----------

// The answer comes as a stream of Server-Sent Events: stage, filters, candidates, result.
// onEvent(name, data) is called for each one as soon as it arrives.
export function askStream(body, onEvent, signal) {
  return streamPost("/api/ai/ask", body, onEvent, signal);
}

// Deep dive (AI web research on one place): stage, search, sources, then result.
export function deepDiveStream(body, onEvent, signal) {
  return streamPost("/api/ai/deep-dive", body, onEvent, signal);
}

async function streamPost(url, body, onEvent, signal) {
  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError("Cannot reach the server. Is the backend running?", 0);
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const message =
      data && typeof data.detail === "string" ? data.detail : `Something went wrong (${response.status})`;
    throw new ApiError(message, response.status);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let end = buffer.indexOf("\n\n");
    while (end >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let name = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) name = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) onEvent(name, JSON.parse(data));
      end = buffer.indexOf("\n\n");
    }
  }
}

// Walking and transit directions in Google Maps (opens their site or app).
export function directionsUrl(origin, place, mode = "walking") {
  const params = new URLSearchParams({
    api: "1",
    origin: `${origin.latitude},${origin.longitude}`,
    destination: `${place.latitude},${place.longitude}`,
    travelmode: mode,
  });
  return `https://www.google.com/maps/dir/?${params}`;
}

// "3 min ago", "2 h ago", "Nov 28"
export function timeAgo(iso) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.round(minutes / 60)} h ago`;
  return formatDay(iso);
}

// ---------- Dates and times (all shown in New York time) ----------

const NY = "America/New_York";

// "Fri, Nov 28"
export function formatDay(iso) {
  return new Date(iso).toLocaleDateString("en-US", {
    timeZone: NY,
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

// "7:00 PM"
export function formatTime(iso) {
  return new Date(iso).toLocaleTimeString("en-US", {
    timeZone: NY,
    hour: "numeric",
    minute: "2-digit",
  });
}

// Today's date in New York, like "2026-11-24" (the format of <input type="date">).
export function todayInNewYork(addDays = 0) {
  const day = new Date(Date.now() + addDays * 86400000);
  return day.toLocaleDateString("en-CA", { timeZone: NY });
}

// Reservations come back as a local date "2026-11-29" and time "19:00:00".
export function formatLocalDate(date) {
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

export function formatLocalTime(time) {
  const [h, m] = time.split(":").map(Number);
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}

// When an event or deal happens, in a few words.
export function promotionWhen(promotion) {
  const { kind, starts_at: start, ends_at: end } = promotion;
  if (kind === "event") {
    return `${formatDay(start)} · ${formatTime(start)} – ${formatTime(end)}`;
  }
  if (new Date(start) <= new Date()) return `Now until ${formatDay(end)}`;
  return `${formatDay(start)} – ${formatDay(end)}`;
}
