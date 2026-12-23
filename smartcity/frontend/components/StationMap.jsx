// Carte des stations (Leaflet + fond OpenStreetMap, gratuit et sans compte).
// - `stations` : repères cliquables ; `fromId` / `toId` : départ et arrivée (ligne tracée entre les deux).
// - `route` : parcours réel (liste de [lat, lng]) ; la partie qui traverse une alerte de `hitIds` passe en rouge.
// - `alertes` : zones de circulation (bouchon, accident…) dessinées en cercles qui pulsent.
// - `onMapClick` + `marker` : mode « choisir une position » (station de l'admin, emplacement d'une alerte).
// - `me` + `radiusKm` + `nearIds` : position du citoyen, cercle de disponibilité et stations à l'intérieur.
// - `moves` : déplacements de véhicules (rééquilibrage), flèches courbes animées ; `activeMove` met l'un d'eux en avant.
// - `focus` : points à cadrer (la carte s'y déplace quand ils changent). Une station peut imposer son repère via `s.pin`.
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

/** Déplacements du rééquilibrage : courbe animée de la station qui donne vers celle qui reçoit, avec le nombre. */
function drawMoves(g, map, moves, activeId) {
  const Z = 14; // calcul en pixels à un zoom fixe : la courbe garde sa forme à tous les zooms
  for (const mv of moves) {
    const a = map.project(mv.from, Z);
    const b = map.project(mv.to, Z);
    const d = b.subtract(a);
    // Point de contrôle décalé sur la droite du trajet : un aller et un retour entre deux stations ne se superposent pas.
    const c = a.add(d.multiplyBy(0.5)).add(L.point(-d.y, d.x).multiplyBy(0.18));
    const pts = [];
    for (let i = 0; i <= 24; i++) {
      const t = i / 24;
      pts.push(map.unproject(a.multiplyBy((1 - t) ** 2).add(c.multiplyBy(2 * (1 - t) * t)).add(b.multiplyBy(t * t)), Z));
    }
    const on = activeId == null || activeId === mv.id;
    const color = mv.urgent ? "#e0603a" : "#087a5b";
    L.polyline(pts, { color, weight: on ? 9 : 5, opacity: on ? 0.18 : 0.08, lineCap: "round", interactive: false }).addTo(g);
    L.polyline(pts, { color, weight: on ? 4 : 3, opacity: on ? 1 : 0.35, lineCap: "round", className: "st-move-line" })
      .bindTooltip(esc(mv.label), { sticky: true })
      .addTo(g);
    // Pastille au milieu de la courbe : flèche dans le sens du trajet + nombre de véhicules.
    const mid = map.unproject(a.multiplyBy(0.25).add(c.multiplyBy(0.5)).add(b.multiplyBy(0.25)), Z);
    const angle = (Math.atan2(d.y, d.x) * 180) / Math.PI;
    const html = `<div class="st-move${on ? "" : " st-move--dim"}" style="--c:${color}"><svg viewBox="0 0 24 24" style="rotate:${angle}deg"><path d="M4 12h14M12 5l7 7-7 7"/></svg><b>${esc(mv.count)}</b></div>`;
    L.marker(mid, { icon: L.divIcon({ className: "", iconSize: [0, 0], html }), zIndexOffset: on ? 700 : 650, keyboard: false, interactive: false }).addTo(g);
  }
}

const NONE = []; // même tableau à chaque rendu : la carte n'est pas redessinée pour rien

export default function StationMap({ stations = NONE, fromId = null, toId = null, route = null, alertes = NONE, hitIds = NONE, flows = NONE, onPick, onMapClick, marker = null, markerLabel = "Nouvelle station", me = null, radiusKm = null, nearIds = NONE, onMeMove, moves = NONE, activeMove = null, focus = null, className = "" }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const handlers = useRef({});
  handlers.current = { onPick, onMapClick, onMeMove };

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
    if (moves.length) drawMoves(g, map.current, moves, activeMove);
    if (me && radiusKm) {
      L.circle([me.lat, me.lng], { radius: radiusKm * 1000, color: "#087a5b", weight: 2, dashArray: "6 8", fillColor: "#c8f169", fillOpacity: 0.16, className: "st-radius", interactive: false }).addTo(g);
    }
    for (const a of alertes) drawAlert(g, a, hitIds.includes(a.id));
    if (route?.length > 1) drawRoute(g, route, hits);
    else if (from && to) L.polyline([[from.lat, from.lng], [to.lat, to.lng]], { color: "#0b2a23", weight: 4, dashArray: "2 10", lineCap: "round" }).addTo(g);
    for (const s of stations) {
      const kind = s.pin?.kind ?? (s.id === fromId ? "from" : s.id === toId ? "to" : s.units === 0 ? "empty" : nearIds.includes(s.id) ? "near" : s.level === "bas" ? "low" : "");
      const badge = s.pin?.badge ?? (s.id === fromId ? "A" : s.id === toId ? "B" : (s.units ?? "•"));
      const mk = L.marker([s.lat, s.lng], { icon: pin(kind, badge, s.name), zIndexOffset: kind === "from" || kind === "to" ? 500 : 0, riseOnHover: true, keyboard: false }).addTo(g);
      mk.on("click", (e) => (L.DomEvent.stopPropagation(e), handlers.current.onPick?.(s.id)));
    }
    if (marker) L.marker([marker.lat, marker.lng], { icon: pin("new", "+", markerLabel), zIndexOffset: 800, interactive: false }).addTo(g);
    if (me) {
      // Halo de précision : la zone où le citoyen se trouve probablement (position devinée sans GPS).
      if (me.accuracy > 60 && me.accuracy < 30000)
        L.circle([me.lat, me.lng], { radius: me.accuracy, color: "#2f7fe0", weight: 1, opacity: 0.35, fillColor: "#2f7fe0", fillOpacity: 0.07, interactive: false }).addTo(g);
      const movable = !!handlers.current.onMeMove;
      const mk = L.marker([me.lat, me.lng], {
        icon: L.divIcon({ className: "", iconSize: [26, 26], iconAnchor: [13, 13], html: `<div class="st-me${movable ? " st-me--movable" : ""}"><i></i></div>` }),
        zIndexOffset: 900,
        draggable: movable,
        keyboard: false,
        autoPan: true,
      }).addTo(g);
      mk.bindTooltip(movable ? "<b>Vous êtes ici</b><br>Glissez pour corriger" : "<b>Vous êtes ici</b>", { direction: "top", offset: [0, -14], className: "st-me-tip" });
      mk.on("dragstart", () => mk.closeTooltip());
      mk.on("dragend", () => {
        const { lat, lng } = mk.getLatLng();
        handlers.current.onMeMove?.(lat, lng);
      });
    }
  }, [stations, fromId, toId, marker, route, alertes, flows, moves, activeMove, hitIds.join(","), me?.lat, me?.lng, radiusKm, nearIds.join(",")]);

  // Cadrage demandé par la page (ex. le déplacement choisi dans la liste) : à chaque nouveau tableau de points.
  useEffect(() => {
    if (!focus?.length || !map.current) return;
    if (focus.length === 1) map.current.flyTo(focus[0], 14, { duration: 0.8 });
    else map.current.flyToBounds(focus, { padding: [70, 70], maxZoom: 14, duration: 0.8 });
  }, [focus]);

  // La carte se centre sur le citoyen et son cercle dès qu'il se localise ou change de rayon.
  useEffect(() => {
    if (!me || !map.current) return;
    const bounds = L.latLng(me.lat, me.lng).toBounds((radiusKm || 1) * 2000);
    map.current.flyToBounds(bounds, { padding: [30, 30], duration: 0.8, maxZoom: 15 });
  }, [me?.lat, me?.lng, radiusKm]);

  // Leaflet ajoute ses propres classes au bloc de la carte : React ne doit jamais réécrire sa className
  // (sinon le fond de carte disparaît). Ce qui change selon l'état va sur le cadre autour.
  return (
    <div className={`st-map ${onMapClick ? "st-map--pick" : ""} ${className}`}>
      <div ref={el} className="size-full" role="application" aria-label="Carte des stations" />
    </div>
  );
}
