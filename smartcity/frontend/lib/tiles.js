// Fond de carte commun : OpenStreetMap, avec bascule vers Esri si ses images n'arrivent pas
// (erreurs répétées, ou chargement bloqué sans erreur : réseau lent, limite de requêtes).
import L from "leaflet";

const OSM = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
// Sans clé d'API (CARTO en demande une depuis un serveur local).
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
const ESRI_ATTRIBUTION = "Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap";
const WAIT_MS = 5000;

export function addBaseTiles(map) {
  // OpenStreetMap refuse les images demandées sans « Referer » ; Django le masque par défaut (same-origin).
  const osm = L.tileLayer(OSM, { attribution: OSM_ATTRIBUTION, maxZoom: 19, referrerPolicy: "strict-origin-when-cross-origin" }).addTo(map);
  let loaded = 0;
  let errors = 0;
  let switched = false;

  const fallback = () => {
    if (switched || !map.hasLayer(osm)) return;
    switched = true;
    map.removeLayer(osm);
    L.tileLayer(ESRI, { attribution: ESRI_ATTRIBUTION, maxZoom: 19 }).addTo(map);
  };

  osm.on("tileload", () => loaded++);
  osm.on("tileerror", () => ++errors >= 3 && loaded === 0 && fallback());
  const timer = setTimeout(() => loaded === 0 && fallback(), WAIT_MS);
  map.on("unload", () => clearTimeout(timer));
}
