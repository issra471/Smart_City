// Carte des signalements (Leaflet + OpenStreetMap).
// - `reports` : épingles colorées selon le statut, avec l'icône de la catégorie ;
// - `selectedId` / `onSelect` : épingle mise en avant, la carte s'y déplace ;
// - `pick` = { pos, onPick } : mode « placer le problème » (clic sur la carte, épingle déplaçable, « Ma position ») ;
// - `districts` : quartiers suivis par le citoyen, dessinés en cercle sous les épingles ;
// - `hotspots` : points noirs (endroits où les problèmes reviennent), en cercles jaune / orange / rouge.
import { useEffect, useRef, useState } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LoaderCircle, LocateFixed, MapPin } from "lucide-react";
import { addBaseTiles } from "../lib/tiles";
import { REPORT_COLORS, REPORT_ICONS } from "../lib/ui";
import "./report-map.css";
import "./station-map.css"; // libellés des quartiers (.qt-label)

const NONE = [];
const HOTSPOT_COLOR = { jaune: "#d99a16", orange: "#e07b2a", rouge: "#d6452b" };
const HOTSPOT_PX = { jaune: 24, orange: 32, rouge: 42 }; // taille fixe à l'écran : visible à tous les zooms, autour des épingles
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const TUNIS = [36.835, 10.24];

const svg = new Map();
const iconSvg = (Icon) => {
  if (!svg.has(Icon)) svg.set(Icon, renderToStaticMarkup(<Icon size={16} strokeWidth={2.4} />));
  return svg.get(Icon);
};
// Par défaut : signalements d'infrastructure (icône = catégorie, couleur = statut).
const defaultIcon = (r) => REPORT_ICONS[r.category] || MapPin;
const defaultColor = (r) => REPORT_COLORS[r.status] || "#0b2a23";

const reportIcon = (r, selected, faded, iconFor, colorFor) =>
  L.divIcon({
    className: "",
    iconSize: [0, 0],
    html: `<div class="rp-pin${selected ? " rp-pin--on" : ""}${faded ? " rp-pin--faded" : ""}" style="--c:${colorFor(r)}">${iconSvg(iconFor(r) || MapPin)}</div>`,
  });
const pickIcon = L.divIcon({ className: "", iconSize: [0, 0], html: `<div class="rp-new"><span></span></div>` });
const userIcon = L.divIcon({ className: "", iconSize: [0, 0], html: `<div class="rp-user"><span></span></div>` });

export default function ReportMap({ reports = [], selectedId = null, onSelect, pick = null, userLocation = null, iconFor = defaultIcon, colorFor = defaultColor, districts = NONE, hotspots = NONE, label = "Carte des signalements", className = "" }) {
  const el = useRef(null);
  const map = useRef(null);
  const layer = useRef(null);
  const zones = useRef(null);
  const userLayer = useRef(null);
  const pickMarker = useRef(null);
  const cb = useRef({});
  cb.current = { onSelect, onPick: pick?.onPick };
  const [locating, setLocating] = useState(false);
  const [locError, setLocError] = useState("");

  useEffect(() => {
    const m = L.map(el.current, { scrollWheelZoom: false }).setView(TUNIS, 12);
    addBaseTiles(m);
    zones.current = L.layerGroup().addTo(m);
    userLayer.current = L.layerGroup().addTo(m);
    layer.current = L.layerGroup().addTo(m);
    m.on("click", (e) => cb.current.onPick?.(e.latlng.lat, e.latlng.lng));
    map.current = m;
    if (pick?.pos) m.setView([pick.pos.lat, pick.pos.lng], 17);
    else {
      const bounds = L.latLngBounds(reports.filter((r) => r.lat != null).map((r) => [r.lat, r.lng]));
      for (const d of districts) bounds.extend(L.latLng(d.lat, d.lng).toBounds(d.radius * 2));
      if (bounds.isValid() && !bounds.getNorthEast().equals(bounds.getSouthWest())) m.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
      else if (bounds.isValid()) m.setView(bounds.getCenter(), 15);
    }
    const t = setTimeout(() => m.invalidateSize(), 500);
    return () => (clearTimeout(t), m.remove());
  }, []);

  // Quartiers suivis : cercle en pointillés, nom sous le cercle (les épingles pointent vers le bas : elles ne le cachent pas).
  useEffect(() => {
    const g = zones.current;
    g.clearLayers();
    for (const d of districts) {
      L.circle([d.lat, d.lng], { radius: d.radius, color: "#0b2a23", weight: 2.5, dashArray: "8 7", fillColor: "#c8f169", fillOpacity: 0.14, interactive: false }).addTo(g);
      const bottom = [d.lat - d.radius / 111320, d.lng];
      L.tooltip({ permanent: true, direction: "bottom", offset: [0, 4], className: "qt-label qt-label--on", interactive: false }).setLatLng(bottom).setContent(`Mon quartier · ${esc(d.name)}`).addTo(g);
    }
    // Points noirs : plus il y a de problèmes au même endroit, plus le cercle est grand et rouge.
    for (const h of hotspots) {
      const color = HOTSPOT_COLOR[h.level];
      L.circleMarker([h.lat, h.lng], { radius: HOTSPOT_PX[h.level], color, weight: 3, fillColor: color, fillOpacity: 0.25, className: h.level === "rouge" ? "st-alert" : "" })
        .bindTooltip(`<b>🔥 ${esc(h.summary)}</b><br>${esc(h.address || "")}${h.district ? ` · ${esc(h.district)}` : ""}`, { sticky: true, className: "st-alert-popup" })
        .addTo(g);
    }
  }, [districts, hotspots]);

  // Épingles des signalements.
  useEffect(() => {
    const g = layer.current;
    g.clearLayers();
    for (const r of reports) {
      if (r.lat == null) continue;
      const on = r.id === selectedId;
      const mk = L.marker([r.lat, r.lng], { icon: reportIcon(r, on, !!pick && !on, iconFor, colorFor), zIndexOffset: on ? 600 : 0, riseOnHover: true, keyboard: false, title: r.title }).addTo(g);
      if (r.volunteer_count > 0) {
        const vLabel = `${r.volunteer_count} volontaire${r.volunteer_count > 1 ? "s" : ""} en route`;
        mk.bindTooltip(`<b>${esc(r.title)}</b><br>${esc(vLabel)}`, { direction: "top", offset: [0, -10] });
      }
      mk.on("click", (e) => (L.DomEvent.stopPropagation(e), cb.current.onSelect?.(r.id)));
    }
  }, [reports, selectedId, !!pick]);

  // La carte va vers l'épingle choisie.
  useEffect(() => {
    const r = reports.find((x) => x.id === selectedId);
    if (r?.lat != null && !pick) map.current.flyTo([r.lat, r.lng], Math.max(map.current.getZoom(), 15), { duration: 0.6 });
  }, [selectedId]);

  // Position de l'utilisateur (« Vous êtes ici ») et cercle de rayon (mode « Autour de moi »).
  useEffect(() => {
    const g = userLayer.current;
    const m = map.current;
    if (!g || !m) return;
    g.clearLayers();
    if (!userLocation || userLocation.lat == null || userLocation.lng == null) return;

    const { lat, lng, radius } = userLocation;
    L.marker([lat, lng], { icon: userIcon, zIndexOffset: 700, keyboard: false })
      .bindTooltip("Vous êtes ici", { direction: "top", offset: [0, -10] })
      .addTo(g);

    if (radius) {
      const circle = L.circle([lat, lng], {
        radius,
        color: "#087a5b",
        weight: 2,
        dashArray: "6 6",
        fillColor: "#c8f169",
        fillOpacity: 0.16,
        interactive: false,
      }).addTo(g);
      m.fitBounds(circle.getBounds(), { padding: [30, 30], maxZoom: 16 });
    } else {
      const bounds = L.latLngBounds([[lat, lng]]);
      for (const r of reports) {
        if (r.lat != null) bounds.extend([r.lat, r.lng]);
      }
      if (bounds.getNorthEast().equals(bounds.getSouthWest())) m.setView([lat, lng], 14);
      else m.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
    }
  }, [userLocation?.lat, userLocation?.lng, userLocation?.radius]);

  // Épingle du nouveau signalement (déplaçable).
  const pos = pick?.pos;
  useEffect(() => {
    const m = map.current;
    if (!pos) {
      pickMarker.current?.remove();
      pickMarker.current = null;
      return;
    }
    if (!pickMarker.current) {
      pickMarker.current = L.marker([pos.lat, pos.lng], { icon: pickIcon, draggable: true, zIndexOffset: 1000, keyboard: false }).addTo(m);
      pickMarker.current.on("dragend", (e) => {
        const p = e.target.getLatLng();
        cb.current.onPick?.(p.lat, p.lng);
      });
    } else pickMarker.current.setLatLng([pos.lat, pos.lng]);
  }, [pos?.lat, pos?.lng]);

  function locate() {
    if (!navigator.geolocation) return setLocError("La localisation n'est pas disponible sur cet appareil.");
    setLocating(true);
    setLocError("");
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLocating(false);
        const { latitude: lat, longitude: lng } = p.coords;
        map.current.flyTo([lat, lng], 17, { duration: 0.8 });
        cb.current.onPick?.(lat, lng);
      },
      () => (setLocating(false), setLocError("Position introuvable. Autorisez la localisation ou cliquez sur la carte.")),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  return (
    <div className={`relative isolate overflow-hidden ${pick ? "rp-picking" : ""} ${className}`}>
      {/* className fixe : Leaflet y ajoute ses propres classes, React ne doit pas les effacer. */}
      <div ref={el} className="rp-map size-full" role="application" aria-label={label} />
      {pick && (
        <div className="pointer-events-none absolute inset-x-3 top-3 z-[500] flex flex-col items-end gap-2">
          <button
            type="button"
            onClick={locate}
            disabled={locating}
            className="pointer-events-auto flex cursor-pointer items-center gap-2 rounded-full bg-deep px-4 py-2.5 text-sm font-semibold text-paper shadow-lg transition hover:bg-ink disabled:opacity-70"
          >
            {locating ? <LoaderCircle className="size-4 animate-spin" /> : <LocateFixed className="size-4 text-lime" />} Ma position
          </button>
          {locError && <p className="pointer-events-auto max-w-xs rounded-2xl bg-paper px-3 py-2 text-xs text-[#b4532f] shadow-lg">{locError}</p>}
        </div>
      )}
    </div>
  );
}
