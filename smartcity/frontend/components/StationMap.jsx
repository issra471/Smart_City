// Carte des stations (Leaflet + fond OpenStreetMap, gratuit et sans compte).
// - `stations` : repères cliquables ; `fromId` / `toId` : départ et arrivée (ligne tracée entre les deux).
// - `route` : parcours réel (liste de [lat, lng]) ; la partie qui traverse une alerte de `hitIds` passe en rouge.
// - `alertes` : zones de circulation (bouchon, accident…) dessinées en cercles qui pulsent.
// - `onMapClick` + `marker` : mode « choisir une position » (station de l'admin, emplacement d'une alerte).
import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./station-map.css";
import { alertColor, alertEmoji, alertTitle, insideAlert } from "../lib/alertes";
import { addBaseTiles } from "../lib/tiles";
import { fmtRelative } from "../lib/ui";

const TUNIS = [36.85, 10.27];

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const pin = (kind, badge, label) =>
  L.divIcon({ className: "", iconSize: [0, 0], html: `<div class="st-pin ${kind ? `st-pin--${kind}` : ""}"><b>${esc(badge)}</b>${label ? `<span>${esc(label)}</span>` : ""}</div>` });

function drawAlert(g, a, hit) {
  const color = alertColor(a);
  // Cercle non cliquable : un clic dedans place quand même un repère quand on signale.
  L.circle([a.lat, a.lng], { radius: a.radius, color, weight: hit ? 3 : 2, fillColor: color, fillOpacity: 0.22, className: "st-alert", interactive: false }).addTo(g);
  const info = `<b>${esc(alertEmoji(a))} ${esc(alertTitle(a))}</b><br><span>${esc(fmtRelative(a.date))}${a.confirmations ? ` · confirmé par ${a.confirmations}` : ""}${a.by_admin ? " · par la ville" : ""}</span>`;
  L.marker([a.lat, a.lng], { icon: L.divIcon({ className: "", iconSize: [0, 0], html: `<div class="st-alert-pin${hit ? " st-alert-pin--hit" : ""}" style="--c:${color}">${esc(alertEmoji(a))}</div>` }), zIndexOffset: 600, keyboard: false })
    .bindPopup(info, { className: "st-alert-popup" })
    .addTo(g);
}

function drawRoute(g, points, hits) {
  L.polyline(points, { color: "#087a5b", weight: 6, opacity: 0.9, lineCap: "round", lineJoin: "round", interactive: false }).addTo(g);
  // Morceaux du parcours qui traversent une alerte : en rouge par-dessus.
  let run = [];
  const flush = () => (run.length > 1 && L.polyline(run, { color: "#e0603a", weight: 7, lineCap: "round", interactive: false, className: "st-route-hit" }).addTo(g), (run = []));
  for (let i = 0; i < points.length - 1; i++) {
    const mid = [(points[i][0] + points[i + 1][0]) / 2, (points[i][1] + points[i + 1][1]) / 2];
    if (hits.some((a) => insideAlert(mid, a))) {
      if (!run.length) run.push(points[i]);
      run.push(points[i + 1]);
    } else flush();
  }
  flush();
}

/** Flux entre stations : trait d'autant plus épais que le trajet est fréquent. */
function drawFlows(g, flows) {
  const max = Math.max(1, ...flows.map((f) => f.count));
  for (const f of flows)
    L.polyline([f.from, f.to], { color: "#087a5b", weight: 2 + (8 * f.count) / max, opacity: 0.75, lineCap: "round" })
      .bindTooltip(`${esc(f.label)} : ${f.count} trajets`, { sticky: true })
      .addTo(g);
}

const NONE = []; // même tableau à chaque rendu : la carte n'est pas redessinée pour rien

export default function StationMap({ stations = NONE, fromId = null, toId = null, route = null, alertes = NONE, hitIds = NONE, flows = NONE, onPick, onMapClick, marker = null, markerLabel = "Nouvelle station", className = "" }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const handlers = useRef({});
  handlers.current = { onPick, onMapClick };

  // Création de la carte (une seule fois).
  useEffect(() => {
    const m = L.map(el.current, { scrollWheelZoom: false, zoomControl: true }).setView(TUNIS, 11);
    addBaseTiles(m);
    layer.current = L.layerGroup().addTo(m);
    m.on("click", (e) => handlers.current.onMapClick?.(e.latlng.lat, e.latlng.lng));
    map.current = m;
    const points = stations.map((s) => [s.lat, s.lng]);
    if (points.length > 1) m.fitBounds(points, { paddingTopLeft: [40, 40], paddingBottomRight: [130, 40] }); // place à droite pour les noms
    else if (points.length === 1) m.setView(points[0], 13);
    // La taille du bloc peut changer après l'animation d'entrée de la page.
    const t = setTimeout(() => m.invalidateSize(), 500);
    return () => (clearTimeout(t), m.remove());
  }, []);

  // Repères et ligne du trajet.
  useEffect(() => {
    const g = layer.current;
    g.clearLayers();
    const from = stations.find((s) => s.id === fromId);
    const to = stations.find((s) => s.id === toId);
    const hits = alertes.filter((a) => hitIds.includes(a.id));
    if (flows.length) drawFlows(g, flows);
    for (const a of alertes) drawAlert(g, a, hitIds.includes(a.id));
    if (route?.length > 1) drawRoute(g, route, hits);
    else if (from && to) L.polyline([[from.lat, from.lng], [to.lat, to.lng]], { color: "#0b2a23", weight: 4, dashArray: "2 10", lineCap: "round" }).addTo(g);
    for (const s of stations) {
      const kind = s.id === fromId ? "from" : s.id === toId ? "to" : s.units === 0 ? "empty" : s.level === "bas" ? "low" : "";
      const badge = s.id === fromId ? "A" : s.id === toId ? "B" : (s.units ?? "•");
      const mk = L.marker([s.lat, s.lng], { icon: pin(kind, badge, s.name), zIndexOffset: kind === "from" || kind === "to" ? 500 : 0, riseOnHover: true, keyboard: false }).addTo(g);
      mk.on("click", (e) => (L.DomEvent.stopPropagation(e), handlers.current.onPick?.(s.id)));
    }
    if (marker) L.marker([marker.lat, marker.lng], { icon: pin("new", "+", markerLabel), zIndexOffset: 800, interactive: false }).addTo(g);
  }, [stations, fromId, toId, marker, route, alertes, flows, hitIds.join(",")]);

  // Leaflet ajoute ses propres classes au bloc de la carte : React ne doit jamais réécrire sa className
  // (sinon le fond de carte disparaît). Ce qui change selon l'état va sur le cadre autour.
  return (
    <div className={`st-map ${onMapClick ? "st-map--pick" : ""} ${className}`}>
      <div ref={el} className="size-full" role="application" aria-label="Carte des stations" />
    </div>
  );
}
