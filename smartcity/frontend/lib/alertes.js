// Alertes trafic : parcours entre deux stations, zones traversées, temps de trajet avec les retards.

export const SPEED = { velo: 15, trottinette: 20, scooter: 35, bus: 30 }; // km/h, pour une durée approximative

export const ALERT_LOOK = {
  bouchon: { emoji: "🚗", color: { ralenti: "#d99a16", bloque: "#e0603a" } },
  accident: { emoji: "💥", color: "#d6452b" },
  travaux: { emoji: "🚧", color: "#c2610c" },
  piste: { emoji: "🚲", color: "#7c4dbd" },
};

export const alertColor = (a) => {
  const c = ALERT_LOOK[a.type]?.color;
  return typeof c === "object" ? c[a.level] : c || "#e0603a";
};
export const alertEmoji = (a) => ALERT_LOOK[a.type]?.emoji || "⚠️";
export const alertTitle = (a) => (a.type === "bouchon" ? `Embouteillage ${a.level_label.toLowerCase()}` : a.type_label);

/** Distance en km entre deux points { lat, lng } (à vol d'oiseau). */
export function haversineKm(a, b) {
  const rad = (d) => (d * Math.PI) / 180;
  const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lng - a.lng) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

// Ligne droite découpée en petits morceaux : seule la partie dans une zone passe en rouge sur la carte.
function straightLine(a, b, n = 40) {
  return Array.from({ length: n + 1 }, (_, i) => [a.lat + ((b.lat - a.lat) * i) / n, a.lng + ((b.lng - a.lng) * i) / n]);
}

const cache = new Map();

/** Parcours par les routes (service OSRM gratuit) ; sans Internet, ligne droite. */
export async function routeBetween(a, b) {
  const key = `${a.lat},${a.lng};${b.lat},${b.lng}`;
  if (cache.has(key)) return cache.get(key);
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 4000);
    const res = await fetch(`https://router.project-osrm.org/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=full&geometries=geojson`, { signal: ctrl.signal });
    clearTimeout(timer);
    const route = (await res.json()).routes?.[0];
    if (!route) throw new Error("aucun parcours");
    const result = { points: route.geometry.coordinates.map(([lng, lat]) => [lat, lng]), km: route.distance / 1000, real: true };
    cache.set(key, result);
    return result;
  } catch {
    return { points: straightLine(a, b), km: haversineKm(a, b), real: false };
  }
}

// Mètres sur un plan local autour de la zone (assez précis à l'échelle d'une ville).
const toXY = ([lat, lng], lat0) => [lng * 111320 * Math.cos((lat0 * Math.PI) / 180), lat * 110540];

function distPointSegment(p, a, b) {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const len2 = dx * dx + dy * dy;
  const t = len2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2)) : 0;
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

/** Distance en mètres entre le centre d'une zone et le parcours. */
export function distanceToRoute(points, alert) {
  const p = toXY([alert.lat, alert.lng], alert.lat);
  let min = Infinity;
  for (let i = 0; i < points.length - 1; i++) min = Math.min(min, distPointSegment(p, toXY(points[i], alert.lat), toXY(points[i + 1], alert.lat)));
  return min;
}

export const insideAlert = ([lat, lng], a) => haversineKm({ lat, lng }, a) * 1000 <= a.radius;

/** Alertes que le parcours traverse. */
export const alertsOnRoute = (points, alertes) => (points?.length > 1 ? alertes.filter((a) => distanceToRoute(points, a) <= a.radius) : []);

export const delayFor = (mode, hits) => hits.reduce((n, a) => n + (a.delay?.[mode] || 0), 0);

/** Durée en minutes pour ce véhicule, retards des alertes compris. */
export const travelMinutes = (km, mode, hits = []) => Math.max(1, Math.round((km / SPEED[mode]) * 60)) + delayFor(mode, hits);
